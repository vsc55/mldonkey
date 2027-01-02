(* Copyright 2001, 2002 b8_bavard, b8_fee_carabine, INRIA *)
(*
    This file is part of mldonkey.

    mldonkey is free software; you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation; either version 2 of the License, or
    (at your option) any later version.

    mldonkey is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with mldonkey; if not, write to the Free Software
    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
*)

open CommonInteractive
open Printf2
open CommonShared
open CommonEvent
open CommonRoom
open CommonComplexOptions
open CommonUser
open CommonSearch
open CommonNetwork
open CommonResult
open GuiTypes
open GuiProto
open CommonTypes
open CommonFile
open CommonClient
open CommonServer
open Options
open BasicSocket
open TcpBufferedSocket
open CommonOptions
open CommonGlobals
open CommonUserDb

module P = GuiProto

let log_prefix = "[dIface]"

let lprintf_nl fmt =
  lprintf_nl2 log_prefix fmt

let lprintf_n fmt =
  lprintf2 log_prefix fmt

let binary_gui_send gui t =
  match gui.gui_sock with
    None -> 
      Fifo.put core_gui_fifo t
  | Some sock ->
      try
        GuiEncoding.gui_send (GuiEncoding.to_gui gui.gui_proto_to_gui_version) 
        sock t
      with UnsupportedGuiMessage -> 
(* the message is probably not supported by this GUI *)

          ()
  
let gift_gui_send gui t =
  match gui.gui_sock with
    None -> 
      Fifo.put core_gui_fifo t
  | Some sock ->
      try
        GiftEncoding.gui_send gui sock t
      with UnsupportedGuiMessage -> 
(* the message is probably not supported by this GUI *)
          ()

let gui_send gui t =
  gui.gui_send gui t

(* if it understands this message as in version 46 *)
let gui_has_46 gui opcode =
  gui.gui_proto_to_gui_version.(opcode) > 45

(* The options that wait for a restart: to the admins that got all the options, in
   gui_initialize and when the list changes *)
let send_restart_pending gui first =
  if (first || gui.gui_restart <> None) && gui_has_46 gui 63
    && user2_is_admin gui.gui_conn.conn_user.ui_user then
    let list = CommonInteractive.options_waiting_for_restart () in
    if gui.gui_restart <> Some list then begin
        gui.gui_restart <- Some list;
        gui_send gui (P.Restart_pending list)
      end

let binary_result_handler gui num r =
  gui_send gui (P.Search_result (num, r.stored_result_num, None)) 

let gift_result_handler gui num r =
  gui.gui_id_counter <- gui.gui_id_counter + 1;
  gui_send gui (P.Search_result (num, gui.gui_id_counter, Some 
      (IndexedResults.get_result r))) 
          
let gui_can_write gui =
  match gui.gui_sock with
    None -> not !gui_reconnected
  | Some sock -> TcpBufferedSocket.can_write sock
          
let update_events gui update user_num map =
  if not gui.gui_poll then
    let gui_num = gui.gui_num in
    if update = 0 then
      addevent map user_num true
    else
    if update > 0 then
      (if update < gui_num then
          addevent map user_num true)
    else
      (if - update < gui_num then
          addevent map user_num true
        else
          addevent map user_num false)      
  
let update_user_info user =
  let impl = as_user_impl user in
  let update = impl.impl_user_update in
  let user_num = impl.impl_user_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update user_num (gui.gui_events.gui_users)
      );
      impl.impl_user_update <- !gui_counter
    end
  
let update_client_info client =
  let impl = as_client_impl client in
  let update = impl.impl_client_update in
  let client_num = impl.impl_client_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          if gui.gui_events.gui_interested_in_sources ||
            impl.impl_client_type land client_friend_tag <> 0 then begin
(*              lprintf "++++ adding client %b\n" gui.gui_events.gui_interested_in_sources; *)
              update_events gui update client_num (gui.gui_events.gui_clients)
            end
      );
      impl.impl_client_update <- !gui_counter
    end
  
let update_server_info server =
  let impl = as_server_impl server in
  let update = impl.impl_server_update in
  let server_num = impl.impl_server_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update server_num ( gui.gui_events.gui_servers)
      );
      impl.impl_server_update <- !gui_counter
    end
  
let update_file_info file =
  let impl = as_file_impl file in
  let update = impl.impl_file_update in
  let file_num = impl.impl_file_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update file_num (gui.gui_events.gui_files)
      );
      impl.impl_file_update <- !gui_counter
    end
  
let update_room_info room =
  let impl = as_room_impl room in
  let update = impl.impl_room_update in
  let room_num = impl.impl_room_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update room_num (gui.gui_events.gui_rooms)
      );
      impl.impl_room_update <- !gui_counter
    end
  
let update_network_info n =
  let update = 0 in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update n.network_num (gui.gui_events.gui_networks)
      );
    end
  
let update_result_info r =
  let r = IndexedResults.get_result r in
(*  let update = r.result_update in
  let result_num = r.result_num in
  if update < !gui_counter then begin *)
      with_guis (fun gui -> 
          update_events gui 0 r.result_num ( gui.gui_events.gui_results)
      ) (* ;
      r.result_update <- !gui_counter
    end *)
  
let update_shared_info shared =
  let impl = as_shared_impl shared in
  let update = impl.impl_shared_update in
  let shared_num = impl.impl_shared_num in
  if update < !gui_counter then begin
      with_guis (fun gui -> 
          update_events gui update shared_num ( gui.gui_events.gui_shared_files)
      );
      impl.impl_shared_update <- !gui_counter
    end

  
let catch m f =
  try f () with e ->
      lprintf "Exception %s for message %s\n" (Printexc2.to_string e) m

let send_event gui ev = 
  match ev with
  | Room_add_user_event (room, user) ->
      gui_send gui (P.Room_add_user (room_num room, user_num user)) 
      
  | Room_remove_user_event (room, user) ->
      gui_send gui (P.Room_remove_user (room_num room, user_num user))
      
  | Room_message_event (_, room, msg) ->            
      gui_send gui (P.Room_message (room_num room, msg))
      
  | Client_new_file_event (c, dirname, r) ->
      gui_send gui (P.Client_file (client_num c, dirname, 
                    r.stored_result_num) )

  | File_add_source_event (f,c) ->
      if gui.gui_events.gui_interested_in_sources then
        gui_send gui (P.File_add_source (file_num f, client_num c));      

  | File_update_availability (f,c,avail) ->
      gui_send gui (P.File_update_availability (file_num f, client_num c,avail));      
      
  | File_remove_source_event (f,c) ->
      if gui.gui_events.gui_interested_in_sources then
         gui_send gui (P.File_remove_source (file_num f, client_num c));      
      
  | Server_new_user_event (s,u) ->
      gui_send gui (P.Server_user (server_num s, user_num u))
      
  | Search_new_result_event (for_gui, events, int, r) ->      
      for_gui int r
(*      gui_send gui (P.Search_result (int, result_num r)) *)
    
  | Console_message_event msg ->
      gui_send gui (P.Console msg)

  | File_commit_error_event (file, reason) ->
      let user = gui.gui_conn.conn_user.ui_user in
      if user2_allow_file_view file user then
        gui_send gui (P.Console ("Failure: " ^ commit_error_text file user reason ^ "\n"))

  (* GUIs recognize it by the start of the text: don't change it *)
  | File_warning_event (file, text) ->
      let user = gui.gui_conn.conn_user.ui_user in
      if user2_allow_file_view file user then
        gui_send gui (P.Console (Printf.sprintf "\nWARNING: download %s: %s\n"
          (file_num_and_name file user) text))

  | User_message_event f ->
      (match f gui.gui_conn.conn_user.ui_user with
      | Some msg -> gui_send gui (P.Console msg)
      | None -> ())

  | Root_console_message_event msg ->
      if user2_is_admin gui.gui_conn.conn_user.ui_user then gui_send gui (P.Console msg)

  | Network_info_event n ->
      gui_send gui (P.Network_info (network_info n))

  | Shared_removed_event num ->
      if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
        gui_send gui (P.Shared_file_unshared num)

  | _ ->  lprintf "Event not treated\n"
    
let send_update_file gui file_num update =
  let file = file_find file_num in
  if user2_can_view_file gui.gui_conn.conn_user.ui_user (file_owner file) (file_group file) then
  begin
  let impl = as_file_impl file in
  let file_info = if update then
      P.File_info (file_info file) 
    else
      P.File_downloaded (impl.impl_file_num,
        impl.impl_file_downloaded,
        file_download_rate impl,
        impl.impl_file_last_seen)
  in
  gui_send gui file_info
  end

let send_update_user gui user_num update =
  let user = user_find user_num in
  let user_info = P.User_info (user_info user) in
  gui_send gui user_info
  
let send_update_network gui network_num update =
  let network = network_find_by_num network_num in
  let network_info = P.Network_info (network_info network) in
  gui_send gui network_info
  
let send_update_client gui client_num update =
  let client = client_find client_num in
  let impl = as_client_impl client in
  let client_info = if update then
      P.Client_info (client_info client) 
    else
      P.Client_state (
        impl.impl_client_num, 
        impl.impl_client_state) 
  in
  gui_send gui client_info
  
let send_update_server gui server_num update =
  let server = server_find server_num in
  let impl = as_server_impl server in
  let server_info = if update then
      P.Server_info (server_info server) 
    else
      P.Server_state (impl.impl_server_num, impl.impl_server_state)
  in
  gui_send gui server_info

let send_update_room gui room_num update =
  let room = room_find room_num in
  let room_info = P.Room_info (room_info room) in
  gui_send gui room_info

let send_update_result gui result_num update =
  let r = find_result result_num in
  let result_info = P.Result_info (IndexedResults.get_result r) in
  gui_send gui result_info  
  
  let send_update_shared gui shfile_num update =
    if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
    let shared = CommonShared.shared_find shfile_num in
    let impl = as_shared_impl shared in
    let msg = if update then
        P.Shared_file_info (shared_info shared)
      else
        P.Shared_file_upload (
          impl.impl_shared_num,
          impl.impl_shared_uploaded, 
          impl.impl_shared_requests)
    in
    gui_send gui msg

let send_update_old gui =
  match gui.gui_events.gui_old_events with
  | ev :: tail ->
      gui.gui_events.gui_old_events <- tail;
      send_event gui ev;
      true
  | [] ->
      match gui.gui_events.gui_new_events with
        [] -> false
      | list ->
          gui.gui_events.gui_old_events <- List.rev list;
          gui.gui_events.gui_new_events <- [];
          true
          
let connecting_writer gui _ =
  try
    let rec iter list =
      if gui_can_write gui then
        match list with
          [] -> if send_update_old gui then iter []
        |  (events, f) :: tail ->
            match events.num_list with
              [] -> iter tail
            | num :: tail ->
                events.num_list <- tail;
                let update = Intmap.find num events.num_map in
                events.num_map <- Intmap.remove num events.num_map ;
                (try f gui num update with _ -> ());
                iter list
    in
    iter [
        (gui.gui_events.gui_files, send_update_file);
        (gui.gui_events.gui_users, send_update_user);
        (gui.gui_events.gui_clients, send_update_client);
        (gui.gui_events.gui_servers, send_update_server);
        (gui.gui_events.gui_rooms, send_update_room);
        (gui.gui_events.gui_results, send_update_result);
        (gui.gui_events.gui_shared_files, send_update_shared);      
        (gui.gui_events.gui_networks, send_update_network);      
      ]

                    
          
          (*
      getevents  gui
        [
        
        (gui.gui_files, send_update_file);
        
        (gui.gui_users, send_update_user);
        
        (gui.gui_clients, send_update_client);
        
        (gui.gui_servers, send_update_server);
        
        (gui.gui_rooms, send_update_room);
        
        (gui.gui_results, send_update_result);
        
        (gui.gui_shared_files, send_update_shared);
      
      ]
send_update_old        
  *)
  with _ -> ()

let console_messages = Fifo.create ()
        
let gui_closed gui sock  msg =
(*  lprintf "DISCONNECTED FROM GUI %s\n" msg; *)
  guis := List2.removeq gui !guis



let gui_initialize gui = 

  gui.gui_initialized <- true;
  networks_iter_all (fun n ->
      gui_send gui (Network_info (network_info n)));
  gui_send gui (Console (Printf.sprintf "Welcome to MLDonkey %s\n" Autoconf.current_version));
  (match DriverInteractive.real_startup_message gui.gui_conn.conn_user.ui_user with
    Some s -> gui_send gui (Console s);
  | None -> ());
  
  if gui.gui_poll then begin
      
      let gui = gui.gui_events in
      gui.gui_new_events <- [];
      gui.gui_old_events <- [];
      
      gui.gui_files <- create_events ();            
      gui.gui_clients <- create_events ();
      gui.gui_servers <- create_events ();
      gui.gui_rooms <- create_events ();
      gui.gui_users <- create_events ();
      gui.gui_results <- create_events ();
      gui.gui_shared_files <- create_events ();
      gui.gui_networks <- create_events ();
    
    
    end else begin
      
      List.iter (fun c ->
          addevent gui.gui_events.gui_clients (client_num c) true
      ) !!friends;
      
      List.iter (fun file ->
          addevent gui.gui_events.gui_files (file_num file) true;
          let sources = file_active_sources file in
          if gui.gui_events.gui_interested_in_sources then
            List.iter (fun c ->
                addevent gui.gui_events.gui_clients (client_num c) true;
                gui.gui_events.gui_new_events <-
                  (File_add_source_event (file,c))
                :: gui.gui_events.gui_new_events
            ) sources
      ) (user2_filter_files !!files gui.gui_conn.conn_user.ui_user);
      
      List.iter (fun file ->
          addevent gui.gui_events.gui_files (file_num file) true;
      ) !!done_files;
      
      networks_iter_all (fun n ->
          List.iter (fun s ->
              addevent gui.gui_events.gui_servers (server_num s) true
          ) (network_connected_servers n)
      );
      
      server_iter (fun s ->
          addevent gui.gui_events.gui_servers (server_num s) true
      );
      
      rooms_iter (fun room ->
          if room_state room <> RoomClosed then begin
              addevent gui.gui_events.gui_rooms (room_num room) true;
              List.iter (fun user ->
                  lprintf "room add user\n"; 
                  addevent gui.gui_events.gui_users (user_num user) true;
                  gui.gui_events.gui_new_events <-
                    (Room_add_user_event (room,user))
                  :: gui.gui_events.gui_new_events
              ) (room_users room)
            
            end
      );
      
      if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
      shared_iter (fun s ->
          addevent gui.gui_events.gui_shared_files (shared_num s) true
      );
      
      Fifo.iter (fun ev ->
          gui.gui_events.gui_new_events <- ev :: gui.gui_events.gui_new_events
      ) console_messages;                
      
      gui_send gui (
        P.Options_info (simple_options "" downloads_ini (user2_is_admin gui.gui_conn.conn_user.ui_user)));

      networks_iter_all (fun r ->
          List.iter (fun opfile ->
              let prefix = r.network_shortname ^ "-" in
              let args = simple_options prefix opfile (user2_is_admin gui.gui_conn.conn_user.ui_user) in
              gui_send gui (P.Options_info args)) r.network_config_file);

(* Options panels defined in downloads.ini *)
      if user2_is_admin gui.gui_conn.conn_user.ui_user then
      List.iter (fun s ->
          let section = section_name s in
          List.iter (fun o ->
              gui_send gui (
                P.Add_section_option (section, o, option_availability o.option_name))
          ) (strings_of_section_options "" s)
      ) (sections downloads_ini);

(* Options panels defined in users.ini *)
      if user2_is_admin gui.gui_conn.conn_user.ui_user then
      List.iter (fun s ->
          let section = section_name s in
          List.iter (fun o ->
              gui_send gui (
                P.Add_section_option (section, o, option_availability o.option_name))
          ) (strings_of_section_options "" s)
      ) (sections users_ini);

(* Options panels defined in each plugin *)
      if user2_is_admin gui.gui_conn.conn_user.ui_user then
      networks_iter_all (fun r ->
          let prefix = r.network_shortname ^ "-" in
          List.iter (fun file ->
              
              List.iter (fun s ->
                  let _ = section_name s in
                  List.iter (fun o ->
                      gui_send gui (
                        P.Add_plugin_option (r.network_name, o, option_availability o.option_name)
                      )
                  ) (strings_of_section_options prefix s)
              ) (sections file)
          ) r.network_config_file
      );
      
      send_restart_pending gui true;

      gui_send gui (P.DefineSearches (CommonComplexOptions.customized_queries()));
      match gui.gui_sock with
        None -> ()
      | Some sock ->
          TcpBufferedSocket.must_write sock true;
          set_handler sock WRITE_DONE (connecting_writer gui);
    end
  
(* A request that is not done: a text for all the GUIs, and a message for the
   ones that know it. *)
let refuse gui num option reason console text =
  gui_send gui (P.Console console);
  if gui.gui_auth && gui.gui_proto_to_gui_version.(60) > 42 then
    gui_send gui (P.Request_refused {
      P.refused_opcode = gui.gui_request;
      refused_reason = reason;
      refused_num = num;
      refused_option = option;
      refused_text = text;
    })

(* GUIs recognize a refusal by the start of the text: don't change it *)
let not_allowed gui ?(num = -1) ?(option = "") what =
  let text = "You are not allowed to " ^ what in
  refuse gui num option P.Refused_no_permission ("\n" ^ text ^ "\n") text

let failed gui ?(num = -1) ?(option = "") reason text =
  refuse gui num option reason ("Failure: " ^ text ^ "\n") text

let if_admin gui ?num ?option what f =
  if user2_is_admin gui.gui_conn.conn_user.ui_user then f ()
  else not_allowed gui ?num ?option what

(* f on download num if the user is allowed to. Users without rights don't know
   if a download that they can't use exists. *)
let with_file gui num what allowed f =
  let user = gui.gui_conn.conn_user.ui_user in
  match (try Some (file_find num) with Not_found -> None) with
  | Some file when allowed file user -> f file
  | None when user2_is_admin user ->
      failed gui ~num P.Refused_other (Printf.sprintf "There is no download %d" num)
  | file ->
      not_allowed gui ~num (Printf.sprintf "%s download %s" what (match file with
        | Some file -> file_num_and_name file user
        | None -> string_of_int num))

(* if the user can change it: its owner, or an admin *)
let with_own_file gui num f =
  with_file gui num "change" user2_allow_file_admin f

(* if the user can see it: also the group of the file *)
let with_visible_file gui num f =
  with_file gui num "see" user2_allow_file_view f

let max_torrents_in_buffer = 32 * 1024 * 1024

(* Set the options, except the ones that can't be set *)
let set_options gui list =
  let o = gui.gui_conn in
  let gui_type, ip, port =
    match o.conn_info with
    | None -> None, None, None
    | Some (gui_type, (ip, port)) -> Some gui_type, Some ip, Some port
  in
  let refused = List.fold_left (fun refused (name, value) ->
    let old_value = CommonInteractive.get_fully_qualified_options name in
    let refuse reason text = (name, reason, text) :: refused in
    match (if value <> old_value then check_option_can_be_set name) with
    | exception Failure text -> refuse P.Refused_option_fixed text
    | () ->
        try
          CommonInteractive.set_fully_qualified_options name value
            ~user:(Some o.conn_user.ui_user.user_name)
            ~ip:ip ~port:port ~gui_type:gui_type ();
          refused
        with
        | Not_found when old_value = "unknown" ->
            refuse P.Refused_other (Printf.sprintf "There is no option %s" name)
        | Port_refused text -> refuse P.Refused_option_value text
        | _ ->
            refuse P.Refused_option_value (Printf.sprintf "Invalid value for option %s" name))
    [] list in
  match List.rev refused with
  | [] -> ()
  | [name, reason, text] -> failed gui ~option:name reason text
  | (_, reason, _) :: _ as l ->
      let reason =
        if List.for_all (fun (_, r, _) -> r = reason) l then reason else P.Refused_other in
      failed gui reason (String.concat "\n" (List.map (fun (_, _, text) -> text) l))

(* The users and groups that this GUI can see: always, or if they changed and it
   had asked for them *)
let send_accounts gui always =
  if gui.gui_auth && (always || gui.gui_accounts <> None) then
    let user = gui.gui_conn.conn_user.ui_user in
    let accounts = DriverAccounts.accounts ~downloads:false user in
    if always || gui.gui_accounts <> Some accounts then begin
        gui.gui_accounts <- Some accounts;
        gui_send gui (P.Accounts (DriverAccounts.accounts user))
      end

let keep_gui_session gui =
  gui.gui_session <- user_session gui.gui_conn.conn_user.ui_user.user_name

(* The session of a removed user ends, and the ones opened with an old password *)
let check_gui_user gui =
  if gui.gui_auth && gui.gui_sock <> None then
    match refresh_ui_user gui.gui_session gui.gui_conn.conn_user with
    | Some user -> gui.gui_conn.conn_user <- user
    | None ->
        gui.gui_auth <- false;
        match gui.gui_sock with
        | None -> ()
        | Some sock -> TcpBufferedSocket.close sock Closed_by_user

let gui_reader (gui: gui_record) t _ =
  check_gui_user gui;  
  let module P = GuiProto in  
  try
    match t with    
    
    | GuiProtocol version ->
        let version = min GuiProto.best_gui_version version in
        gui.gui_proto_to_gui_version <- Array.make 
          (to_gui_last_opcode + 1) version;
        gui.gui_proto_from_gui_version <- Array.make 
          (from_gui_last_opcode + 1) version;
        if not !verbose_no_login then lprintf_nl "GUI protocol %d" version    
    
    | P.GuiExtensions list ->
        List.iter (fun (ext, bool) ->
            if ext = P.gui_extension_poll then
              (            
                lprintf "Extension POLL %s\n" (string_of_bool bool); 
                gui.gui_poll <- bool
              ) 
        ) list
    
    | P.InterestedInSources interested -> 
(*        lprintf "InterestedInSources %b\n" interested; *)
        let ev = gui.gui_events in
        ev.gui_interested_in_sources <- interested;
(* before the login the user is not known: the sources are sent after it *)
        if interested && gui.gui_auth then begin
            
(*            lprintf "--------- send sources to GUI --------\n"; *)
            List.iter (fun file ->
                List.iter (fun c ->
(*                    lprintf "   ++ send source to GUI --------\n"; *)
                    addevent gui.gui_events.gui_clients (client_num c) true;
                    gui.gui_events.gui_new_events <-
                    (File_add_source_event (file,c))
                    :: gui.gui_events.gui_new_events
                ) (file_active_sources file)
            ) (user2_filter_files !!files gui.gui_conn.conn_user.ui_user);
            
          end
    
    | P.Password (user, pass) ->
        begin
          if not !verbose_no_login then lprintf_nl "GUI connection from user %s" user;
          let login = match gui.gui_sock with
            | Some sock -> check_login (TcpBufferedSocket.peer_ip sock) user pass
            | None -> Login_accepted in
          match gui.gui_sock with
            Some sock when login <> Login_accepted ->
              let seconds = match login with
                | Login_blocked seconds -> seconds
                | Login_accepted | Login_refused -> 0 in
              if seconds > 0 && gui.gui_proto_to_gui_version.(47) < 42 then
                gui_send gui (P.Console (login_blocked_message seconds ^ "\n"));
              gui_send gui (BadPassword seconds);
              set_lifetime sock 5.;
              if not !verbose_no_login then lprintf_nl "GUI connection BAD PASSWORD for user %s" user; 
              TcpBufferedSocket.close sock (Closed_for_error "Bad Password")
          
          | _ ->
              guis := gui :: !guis;
              gui.gui_auth <- true;
              gui.gui_conn.conn_user <- find_ui_user user;
              keep_gui_session gui;
              
              if not gui.gui_initialized then 
                gui_initialize gui;
        
        end
    | _ ->
        if gui.gui_auth then
          let _ =
            if not gui.gui_initialized then 
              gui_initialize gui;
          in
          begin
            match gui.gui_sock with
              None -> ()
            | Some sock ->
                TcpBufferedSocket.set_lifetime sock 3600.;
          end;
          match t with
          | P.Command cmd ->
              let o = gui.gui_conn in
              let buf = o.conn_buf in
              Buffer.reset buf; 
              Buffer.add_string buf "\n----------------------------------\n";
              Printf.bprintf buf "Eval command: %s\n\n" (DriverCommands.line_for_console cmd);
              DriverControlers.eval (ref true) cmd o;
              (* this session continues if it changed its own password *)
              keep_gui_session gui;
              Buffer.add_string buf "\n\n";
              gui_send gui (P.Console (
                  DriverControlers.dollar_escape o false
                    (Buffer.contents buf)))
          
          | P.MessageVersions list ->
              List.iter (fun (opcode, from_guip, proto) ->
                  if from_guip then
                    (if opcode <= from_gui_last_opcode then
                        gui.gui_proto_from_gui_version.(opcode) <- proto)
                  else
                    (if opcode <= to_gui_last_opcode then
                        gui.gui_proto_to_gui_version.(opcode) <- proto)
              ) list
          
          | P.SetOption (name, value) ->
              if_admin gui ~option:name "change options" (fun () ->
                set_options gui [name, value])
          
          | P.CloseSearch (num, forget) ->
              let s = List.assoc num gui.gui_searches in
              if forget then search_forget gui.gui_conn.conn_user s
              else search_close s
          
          | P.SendMessage (num, msg) ->
              begin
                try
                  let room = room_find num in
                  room_send_message room msg
                with _ ->
                    match msg with (* no room ... maybe a private message *)
                      PrivateMessage (num, s) -> 
                        client_say (client_find num) s
                    | _ -> assert false
              end
          
          | P.EnableNetwork (num, bool) ->
              if_admin gui ~num "enable or disable networks" @@ fun () ->
              let n = network_find_by_num num in
              if network_is_enabled n <> bool then
                (try
                    if bool then begin
                        network_check_ports n;
                        network_enable n
                      end
                    else network_disable n;
                  with
                  | Port_refused text -> failed gui ~num P.Refused_option_value text
                  | e ->
                      lprintf "Exception %s in network enable/disable\n" 
                        (Printexc2.to_string e);
                );
              gui_send gui (P.Network_info (network_info n))
          
          | P.ExtendedSearch (num, e) ->
              let user = gui.gui_conn.conn_user in
              let s = 
                if num = -1 then
                  match user.ui_user_searches with
                    [] -> raise Not_found
                  | s :: _ -> s
                else
                  List.assoc num gui.gui_searches in
              networks_iter (fun r -> 
                  if s.search_network = 0 ||
                    r.network_num = s.search_network
                  then
                    network_extend_search r s e)
          
          | P.KillServer -> 
              if user2_is_admin gui.gui_conn.conn_user.ui_user then
                CommonInteractive.clean_exit 0
              else
                not_allowed gui "kill MLDonkey"
          
          | P.Search_query s ->
              
              let search_num = s.GuiTypes.search_num in
              add_timer 60. (fun _ ->
                  gui_send gui (Search_waiting (search_num, 0))
              );
              gui.gui_id_counter <- max gui.gui_id_counter search_num;
              
              let user = gui.gui_conn.conn_user in
              let query = 
                try CommonIndexing.simplify_query
                    (CommonSearch.mftp_query_of_query_entry 
                      s.GuiTypes.search_query)
                with Not_found ->
                    lprintf "Not_found in mftp_query_of_query_entry\n";
                    raise Not_found
              in
              let buf = Buffer.create 100 in
              let num = s.GuiTypes.search_num in
              let search = CommonSearch.new_search user
                  { s with GuiTypes.search_query = query} in
              gui.gui_search_nums <- num ::  gui.gui_search_nums;
              gui.gui_searches <- (num, search) :: gui.gui_searches;
              search.op_search_new_result_handlers <- (fun r ->
                  CommonEvent.add_event
                    (Search_new_result_event (
                      gui.gui_result_handler, gui.gui_events, num, r))
              ) :: search.op_search_new_result_handlers;
              networks_iter (fun r -> 
                  if search.search_network = 0 ||
                    r.network_num = search.search_network
                  then network_search r search buf);
          
          | P.Download_query (filenames, num, force) ->
              let r = find_result num in
              let files = result_download r filenames force gui.gui_conn.conn_user.ui_user in
              List.iter CommonInteractive.start_download files
          
          | P.ConnectMore_query ->
              networks_iter network_connect_servers
          
          | P.Url url ->
              let query_networks url = 
                let refused = ref None in
                if not (networks_iter_until_true
                    (fun n ->
                       try
                         let s,r =
                            network_parse_url n url
                              gui.gui_conn.conn_user.ui_user
                              gui.gui_conn.conn_user.ui_user.user_default_group
                         in r
                       with
                       | Torrent_refused text -> refused := Some text; false
                       | e ->
                         lprintf "Exception %s for network %s\n"
                           (Printexc2.to_string e) (n.network_name);
                         false
                    )) then
                   (match !refused with
                    | Some text -> raise (Torrent_refused text)
                    | None -> lprintf "Unable to match URL\n")
                else
                   lprintf "done\n"
              in
              if (String2.starts_with url "http") then (
                let u = Url.of_string url in
                let module H = Http_client in
                let r = {
                  H.basic_request with
                    H.req_url =  u;
                    H.req_proxy = !CommonOptions.http_proxy;
                    H.req_request = H.HEAD;
                    H.req_max_retry = 10;
                    H.req_user_agent = get_user_agent ();
                } in
                H.whead2 r
                  (fun headers ->
                    (* Combine the list of header fields into one string *)
                    let concat_headers = 
                      (List.fold_right (fun (n, c) t -> n ^ ": " ^ c ^ "\n" ^ t) headers "")
                    in
                    ignore (query_networks concat_headers)
                  )
                  (function
                    | `Not_supported reason ->
                        gui_send gui (P.Console (Printf.sprintf "Failure: %s redirects to https: %s\n"
                          (Url.to_string u) reason))
                    | (`Certificate _ | `Redirection _) as e ->
                        gui_send gui (P.Console (Printf.sprintf "Failure: %s: %s\n"
                          (Url.to_string u) (H.show_error e)))
                    | _ -> ());
                lprintf "Parsing HTTP url..."
                )
              else
                query_networks url
          
          | P.GetUploaders ->
              if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
              gui_send gui (P.Uploaders
                  (List2.tail_map (fun c -> client_num c) 
                  (Intmap.to_list !uploaders)))
          
          | P.GetPending ->
              if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
              gui_send gui (P.Pending (
                  List2.tail_map (fun c -> client_num c)
                  (Intmap.to_list !CommonUploads.pending_slots_map)))
          
          | P.RemoveServer_query num ->
              if_admin gui ~num "remove servers" (fun () ->
                server_remove (server_find num))
          
          | P.SaveOptions_query list ->
              let option = match list with [name, _] -> name | _ -> "" in
              if_admin gui ~option "change options" (fun () ->
                set_options gui list;
                DriverInteractive.save_config ())
          
          | P.RemoveDownload_query num ->
              with_own_file gui num (fun file ->
                file_cancel file gui.gui_conn.conn_user.ui_user)
          
          | P.ViewUsers num -> 
              let s = server_find num in
              server_query_users s
          
          | P.ServerUsers_query num -> 
              let s = server_find num in
              server_query_users s
          
          | P.SetFilePriority (num, prio) ->
              with_own_file gui num (fun file ->
                set_file_priority file prio;
                CommonInteractive.force_download_quotas ())
          
          | P.SaveFile (num, name) ->
              with_own_file gui num (fun file ->
                set_file_best_name file name 0;
                match file_state file with
                  FileDownloaded ->
                    file_save_as file name;
                    (match file_try_commit file with
                    | None -> ()
                    | Some reason ->
                        gui_send gui (P.Console ("Failure: " ^
                          commit_error_text file gui.gui_conn.conn_user.ui_user reason ^ "\n")))
                | _ -> ())
          
          | P.Preview num ->
              with_visible_file gui num file_preview
          
          | P.AddClientFriend num ->
              if_admin gui ~num "add friends" (fun () ->
                friend_add (client_find num))
          
          | P.BrowseUser num ->
              let user = user_find num in
              user_browse_files user
          
          | P.GetClient_files num ->        
              let c = client_find num in
(*        lprintf "GetClient_files %d\n" num;  *)
              List.iter (fun (dirname, r) ->
(* delay sending to update *)
                  client_new_file c dirname r
              ) (client_files c)
          
          | P.GetClient_info num ->
              addevent gui.gui_events.gui_clients num true
          
          | P.GetUser_info num ->
              addevent gui.gui_events.gui_users num true
          
          | P.GetServer_users num ->    
              let s = server_find num in
              let users = server_users s in
              List.iter (fun user ->
                  server_new_user s user
              ) users
          
          | P.GetServer_info num ->
              addevent gui.gui_events.gui_servers num true
          
          | P.GetFile_locations num ->
              with_visible_file gui num (fun file ->
                let clients = file_active_sources file in
                List.iter (fun c ->
                    file_add_source file c
                ) clients)
          
          | P.GetFile_info num ->
              with_visible_file gui num (fun _ ->
                addevent gui.gui_events.gui_files num true)
          
          | P.RenameFile (num, new_name) ->
              with_own_file gui num (fun file ->
                set_file_best_name file new_name 0;
                addevent gui.gui_events.gui_files num true)
          
          | P.ConnectFriend num 
          | P.ConnectClient num
            ->
              let c = client_find num in
              client_connect c
          
          | P.DisconnectClient num ->
              if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
                client_disconnect (client_find num)
              else
                not_allowed gui ~num "disconnect clients"
          
          | P.ConnectServer num -> 
              server_connect (server_find num)
          
          | P.DisconnectServer num -> 
              if_admin gui ~num "disconnect servers" (fun () ->
                server_disconnect (server_find num))
          
          | P.ConnectAll num -> 
              with_own_file gui num file_recover
          
          | P.QueryFormat num ->
              begin
                try
                  with_visible_file gui num (fun file ->
                    let filename = file_disk_name file in
                    let format = CommonMultimedia.get_info filename in
                    set_file_format file format;
                    file_must_update file)
                with _ -> ()
              end
          
          | P.ModifyMp3Tags (num, tag) ->
              begin
                try 
                  with_own_file gui num (fun file ->
                    let filename = file_disk_name file in
                    Mp3tag.Id3v1.write tag filename)
                with 
                  _ -> ()
              end
          
          | P.SwitchDownload (num, resume) ->
              with_own_file gui num (fun file ->
                if resume then
                  file_resume file gui.gui_conn.conn_user.ui_user
                else
                  file_pause file gui.gui_conn.conn_user.ui_user)
          
          | P.FindFriend user -> 
              networks_iter (fun n ->
                  List.iter (fun s -> server_find_user s user) 
                  (network_connected_servers n))
          
          | P.RemoveFriend num -> 
              if_admin gui ~num "remove friends" (fun () ->
                friend_remove (client_find num))
          
          | P.RemoveAllFriends ->
              if_admin gui "remove friends" (fun () ->
                List.iter friend_remove !!friends)
          
          | P.CleanOldServers -> 
              if_admin gui "remove servers" (fun () ->
                networks_iter network_clean_servers)
          
          | P.AddUserFriend num ->
              if_admin gui ~num "add friends" (fun () ->
                user_set_friend (user_find num))
          
          | P.VerifyAllChunks num ->
              with_own_file gui num file_check
          
          | P.Password _ | P.GuiProtocol _ | P.GuiExtensions _ 
          | P.InterestedInSources _ -> 
(* These messages are handled before, since they can be received without
  authentication *)
              assert false

(* version 3 *)
          
          | P.MessageToClient (num, mes) ->
              lprintf "MessageToClient(%d,%s)\n" num mes;
              let c = client_find num in
              client_say c mes
          
          | P.GetConnectedServers ->
              let list = ref [] in
              networks_iter (fun n ->
                  list := network_connected_servers n @ !list);
              gui_send gui (P.ConnectedServers (List2.tail_map
                    server_info !list))
          
          | P.GetDownloadedFiles ->
              gui_send gui (P.DownloadedFiles
                  (List2.tail_map file_info
                    (user2_filter_files !!done_files gui.gui_conn.conn_user.ui_user)))
          
          | P.GetDownloadFiles -> 
              gui_send gui (P.DownloadFiles
                  (List2.tail_map file_info
                    (user2_filter_files !!files gui.gui_conn.conn_user.ui_user)))
          
          | GetSearches ->
              let user = gui.gui_conn.conn_user in
              let searches = user.ui_user_searches in
              List.iter (fun s ->
                  let module P = GuiTypes in
                  gui_send gui (Search {
                      P.search_num = s.search_num;
                      P.search_type = s.search_type;
                      P.search_query = s.search_string;
                      P.search_max_hits = s.search_max_hits;
                      P.search_network = s.search_network;
                    });                  
              ) searches
          
          | GetSearch num ->
              let user = gui.gui_conn.conn_user in
              let searches = user.ui_user_searches in
              (try
                  List.iter (fun s ->
                      if s.search_num = num then begin
(* Send the search description *)
                          let module P = GuiTypes in
                          gui_send gui (Search {
                              P.search_num = num;
                              P.search_type = s.search_type;
                              P.search_query = s.search_string;
                              P.search_max_hits = s.search_max_hits;
                              P.search_network = s.search_network;
                            });
                          
(* Send the results corresponding to this search *)
                          gui.gui_search_nums <- num ::  gui.gui_search_nums;
                          gui.gui_searches <- (num, s) :: gui.gui_searches;
                          s.op_search_new_result_handlers <- (fun r ->
                              CommonEvent.add_event
                                (Search_new_result_event (
                                  gui.gui_result_handler, gui.gui_events, num, r))
                          ) :: s.op_search_new_result_handlers;
                          
                          Intmap.iter (fun _ (_, r) ->
                              CommonEvent.add_event
                                (Search_new_result_event (
                                  gui.gui_result_handler, gui.gui_events, 
                                  num, r))                              
                          ) s.search_results
                          
                        end
                  ) searches                
                with
                | Exit -> ()
                | Not_found ->
                    failwith (Printf.sprintf "No such search %d" num)
              )
          | SetRoomState (num, state) ->
              if num > 0 then begin
                  let room = room_find num in
                  match state with
                    RoomOpened -> room_resume room
                  | RoomClosed -> room_close room
                  | RoomPaused -> room_pause room
                end
  
          | NetworkMessage (num, s) ->
              let n = network_find_by_num num in
              network_gui_message n s gui.gui_conn.conn_user.ui_user
                
          | AddServer_query (num, ip, port) ->
              if_admin gui ~num "add servers" (fun () ->
                let n = network_find_by_num num in
(* [CONTRIBUTE:] change the GUI protocol to transfer an address (ip/name)
  instead of just an ip. *)
                let s = network_add_server n (Ip.addr_of_ip ip) port in
                server_connect s)
          | RefreshUploadStats ->
              if user2_can_view_uploads gui.gui_conn.conn_user.ui_user then
              shared_iter (fun s ->
                  update_shared_info s;
              ) 

          | P.GetVersion ->
              gui_send gui (P.Version Autoconf.current_version)

          | P.GetStats num ->
              let n = network_find_by_num num in
              let l = network_stat_info_list n in
              gui_send gui (P.Stats (num, l))

          | P.GiftAttach (profile, version, client) ->
              let user, pass =
                try
                  let index = String.index profile ':' in
                    String.sub profile 0 (index), 
                    String.sub profile (index+1) (String.length profile - index - 1)
                with Not_found -> profile, "" in
                (match gui.gui_sock with
                  | Some sock when check_login (TcpBufferedSocket.peer_ip sock) user pass <> Login_accepted ->
                      set_lifetime sock 5.;
                      if not !verbose_no_login then lprintf_nl "BAD PASSWORD";
                      TcpBufferedSocket.close sock (Closed_for_error "Bad Password")
                  | _ ->
                      gui.gui_auth <- true;
                      gui.gui_conn.conn_user <- find_ui_user user;
                      keep_gui_session gui;
                      gui_send gui (P.GiftServerAttach ("mldonkey", "1.1")))
          | P.GiftStats ->
              let list = ref [] in
              networks_iter (fun n ->
                  list := (
                    n.network_name, "0", "0", "0"
                  ) :: !list
              );
              gui_send gui (P.GiftServerStats !list)

          (* introduced with protocol 32 *)
          | P.ServerRename (num, name) ->
              if_admin gui ~num "rename servers" (fun () ->
                server_rename (server_find num) name)
          | P.ServerSetPreferred (num, preferred) ->
              if user2_is_admin gui.gui_conn.conn_user.ui_user then
                server_set_preferred (server_find num) preferred
              else
                not_allowed gui ~num "change preferred status"

          | P.GetAccounts -> send_accounts gui true

          | P.GetSystem ->
              if_admin gui "see the state of the server" (fun () ->
                  gui_send gui (P.System (DriverSystem.state ())))
          | P.GetTrackers num ->
              with_visible_file gui num (fun file ->
                  gui_send gui (P.Trackers (num,
                      file_trackers file gui.gui_conn.conn_user.ui_user)))
          | P.GetTorrentFile (kind, num) ->
              (* without the rights, the same answer for the ones that don't exist *)
              let send torrent =
                (match torrent, gui.gui_sock with
                 | Torrent_file_data _, Some sock ->
                     (* it can be bigger than the buffer, and the connection would be closed.
                        Some of them: the program can ask for more before it reads the first one *)
                     TcpBufferedSocket.set_max_output_buffer sock
                       (!!interface_buffer + max_torrents_in_buffer)
                 | _ -> ());
                gui_send gui (P.Torrent_file (kind, num, torrent)) in
              let user = gui.gui_conn.conn_user.ui_user in
              let exists = match file_find num with _ -> true | exception Not_found -> false in
              (match kind with
               | 0 when exists || not (user2_is_admin user) ->
                   with_file gui num "get the torrent of" user2_allow_file_admin (fun file ->
                     send (file_torrent file))
               | 1 ->
                   if_admin gui ~num "get the torrents of the shared files" (fun () ->
                     send (match (as_shared_impl (shared_find num)).impl_shared_file with
                       | Some file -> file_torrent file
                       | None -> Torrent_file_none
                       | exception Not_found -> Torrent_file_none))
               | _ -> send Torrent_file_none)
          | P.GetDisks ->
              if_admin gui "see the state of the server" (fun () ->
                  DriverSystem.disks (fun disks ->
                      (* they can take some seconds *)
                      if user2_is_admin gui.gui_conn.conn_user.ui_user then
                        gui_send gui (P.Disks disks)))

          | P.Account_request (num, request) ->
              let ip = match gui.gui_conn.conn_info with
                | Some (_, (ip, _)) -> ip | None -> Ip.null in
              let r = DriverAccounts.answer gui.gui_conn.conn_user.ui_user ip num
                gui.gui_request request in
              (* this session continues if it changed its own password or name *)
              keep_gui_session gui;
              gui_send gui (P.Account_answer r);
              if r.P.accr_result = P.Acc_done || r.P.accr_result = P.Acc_not_saved then
                send_accounts gui (gui.gui_accounts <> None)

  with 
    Failure s ->
      (match t with
      | P.Command _ -> gui_send gui (Console (Printf.sprintf "Failure: %s\n" s))
      | _ -> failed gui P.Refused_other s)
  | Torrent_refused s -> failed gui P.Refused_other s
  | Torrent_started s ->
      gui_send gui (Console (Printf.sprintf "\nInfo: Torrent %s started\n" s))
  | Torrent_already_exists s ->
      gui_send gui (Console (Printf.sprintf "\nError: Torrent %s is already in download queue\n" s))
  | e ->
      gui_send gui (Console (Printf.sprintf "from_gui: exception %s for message %s\n"
        (Printexc2.to_string e) (GuiProto.string_of_from_gui t)))

let gui_events () = 
  {
      gui_interested_in_sources = true;
      
      gui_new_events = [];
      gui_old_events = [];
      
      gui_files = create_events ();            
      gui_clients = create_events ();
      gui_servers = create_events ();
      gui_rooms = create_events ();
      gui_users = create_events ();
      gui_results = create_events ();
      gui_shared_files = create_events ();
      gui_networks = create_events ();
    
  }
  
let new_gui gui_send gui_auth sock gui_type =
  incr gui_counter;
  let gui = {
      gui_searches = [];
      gui_sock = sock;
      gui_search_nums = [];
      gui_events = gui_events ();
      gui_proto_to_gui_version = Array.make (to_gui_last_opcode+1) 0;
      gui_proto_from_gui_version = Array.make (from_gui_last_opcode+1) 0;
      gui_num = !gui_counter;
      gui_auth = gui_auth;
      gui_session = user_session CommonUserDb.admin_user_name;
      gui_poll = false;
      gui_result_handler = (fun _ _ -> ());
      gui_id_counter = 33000;
      gui_identifiers = Hashtbl.create 1023;
      gui_identifiers_rev = Hashtbl.create 1023;
      gui_initialized = false;
      gui_request = 0;
      gui_accounts = None;
      gui_restart = None;
      gui_conn = { 
        conn_output = TEXT; 
        conn_sortvd = BySize;
        conn_filter = (fun _ -> ()); 
        conn_buf = Buffer.create 100;
        conn_user = find_ui_user CommonUserDb.admin_user_name;
        conn_width = 80; conn_height = 25;
        conn_info =
          match sock with
          | None -> Some (gui_type, (Ip.null, 0));
          | Some t -> Some (gui_type, peer_addr t);
      };
      gui_send = gui_send;
    } in
  gui_send gui (
    P.CoreProtocol 
      (
      GuiProto.best_gui_version,
      GuiProto.to_gui_last_opcode,
      GuiProto.from_gui_last_opcode));
  gui
  
let answers ?(version = GuiProto.best_gui_version) user message =
  let l = ref [] in
  let gui = new_gui (fun _ m -> l := m :: !l) true None GUI in
  gui.gui_conn.conn_user <- user;
  keep_gui_session gui;
(* without the data sent after the login *)
  gui.gui_initialized <- true;
  gui.gui_proto_to_gui_version <- Array.make (to_gui_last_opcode + 1) version;
  gui.gui_proto_from_gui_version <- Array.make (from_gui_last_opcode + 1) version;
  l := [];
  let buf = Buffer.create 100 in
  GuiEncoding.from_gui gui.gui_proto_from_gui_version buf message;
  gui.gui_request <- LittleEndian.get_int16 (Buffer.contents buf) 0;
  gui_reader gui message ();
  List.rev !l

let gui_handler t event = 
  match event with
    TcpServerSocket.CONNECTION (s, Unix.ADDR_INET (from_ip, from_port)) ->
      let from_ip = Ip.of_inet_addr from_ip in
      if not !verbose_no_login then lprintf_nl "GUI connection from %s" (Ip.to_string from_ip);
      (match Ip_set.match_ip !allowed_ips_set from_ip with
      |	true ->
        
        let module P = GuiProto in
        let token = create_token unlimited_connection_manager in
        let sock = TcpBufferedSocket.create_simple token
            "gui connection"
            s in
        
        let gui = new_gui binary_gui_send 
            false (Some sock) GUI in
        gui.gui_result_handler <- binary_result_handler gui;
        TcpBufferedSocket.set_max_output_buffer sock !!interface_buffer;
        TcpBufferedSocket.set_lifetime sock 30.;
        TcpBufferedSocket.set_reader sock (GuiDecoding.gui_cut_messages
            (fun opcode s ->
              if gui.gui_auth || GuiDecoding.before_login opcode then
              try
                let m = GuiDecoding.from_gui gui.gui_proto_from_gui_version opcode s in
                gui.gui_request <- opcode;
                gui_reader gui m sock;
              with GuiDecoding.FromGuiMessageNotImplemented -> ()
          ));
        TcpBufferedSocket.set_closer sock (gui_closed gui);
        TcpBufferedSocket.set_handler sock TcpBufferedSocket.BUFFER_OVERFLOW
          (fun _ -> 
            lprintf "BUFFER OVERFLOW\n"; 
            close sock Closed_for_overflow);
        (* sort GUIs in increasing order of their num *)
        
      | false ->
          if not !verbose_no_login then lprintf_nl "GUI connection from %s rejected (see allowed_ips setting)"
            (Ip.to_string from_ip);
          Unix.close s)
  | _ -> ()
        
let gift_handler t event = 
  match event with
    TcpServerSocket.CONNECTION (s, Unix.ADDR_INET (from_ip, from_port)) ->
      let from_ip = Ip.of_inet_addr from_ip in
      lprintf "Gift: Connection from %s\n" (Ip.to_string from_ip);
      (match Ip_set.match_ip !allowed_ips_set from_ip with
      | true ->
        
        let module P = GuiProto in
        let token = create_token unlimited_connection_manager in
        let sock = TcpBufferedSocket.create_simple token
            "gui connection"
            s in
        
        let gui = new_gui gift_gui_send true (Some sock) GIFT in
        gui.gui_result_handler <- gift_result_handler gui;
        guis := gui :: !guis;
        
        TcpBufferedSocket.prevent_close sock;
        TcpBufferedSocket.set_max_output_buffer sock !!interface_buffer;
        TcpBufferedSocket.set_reader sock (GiftDecoding.gui_cut_messages
            (fun s ->
              let m = GiftDecoding.from_gui gui s in
              gui_reader gui m sock;
              ));
        TcpBufferedSocket.set_closer sock (gui_closed gui);
        TcpBufferedSocket.set_handler sock TcpBufferedSocket.BUFFER_OVERFLOW
          (fun _ -> 
            lprintf "BUFFER OVERFLOW\n"; 
            close sock Closed_for_overflow);
        (* sort GUIs in increasing order of their num *)
        
      | false ->
          lprintf "Connection from IP %s not allowed\n"
            (Ip.to_string from_ip);
          Unix.close s)
  | _ -> ()

      
let add_gui_event ev =
  with_guis (fun gui ->
      gui.gui_events.gui_new_events <- ev :: gui.gui_events.gui_new_events
  )

let rec update_events list = 
  match list with
    [] -> ()
  | event :: tail ->
      (try
          match event with
            Room_info_event room -> 
              update_room_info room
          
          | Room_add_user_event (room, user) ->
              update_room_info room;
              update_user_info user;
              add_gui_event event
          
          | Room_remove_user_event (room, user) ->
              update_room_info room;
              update_user_info user;
              add_gui_event event
          
          | Room_message_event (_, room, msg) ->            
              update_room_info room;
              begin
                match msg with
                  ServerMessage _ -> ()
                | PrivateMessage (user_num, _) 
                | PublicMessage (user_num, _) ->
                    try
                      let user = user_find user_num  in
                      update_user_info user
                    with _ ->
                        lprintf "USER NOT FOUND FOR MESSAGE\n"
              end;
              add_gui_event event
          
          | Shared_info_event sh ->
              (* the other ones only get it after the login and when they ask: for
                 that, it does not count as sent *)
              with_guis (fun gui ->
                  if gui_has_46 gui 48 && not gui.gui_poll then
                    addevent gui.gui_events.gui_shared_files (shared_num sh) true)

          | Shared_removed_event _ ->
              with_guis (fun gui ->
                  if gui_has_46 gui 35 then
                    gui.gui_events.gui_new_events <- event :: gui.gui_events.gui_new_events)
          
          | Result_info_event r ->
              update_result_info r
          
          | Client_info_event c ->
              update_client_info c
          
          | Server_info_event s ->
              update_server_info s
          
          | File_info_event f ->
              update_file_info f
          
          | User_info_event u ->
              update_user_info u
          
          | Network_info_event n ->
              update_network_info n;

          | Client_new_file_event (c,_,r) ->
              update_client_info c;
              update_result_info r;
              add_gui_event event
          
          | File_add_source_event (f,c)
          | File_update_availability (f,c,_) ->
              update_file_info f;
              update_client_info c;
              add_gui_event event
              
          | File_remove_source_event (f,c) ->
              update_file_info f;
              add_gui_event event
              
          | Server_new_user_event (s,u) ->
              update_server_info s;
              update_user_info u;
              add_gui_event event

          | Search_new_result_event (events, gui, int, r) ->
              update_result_info r;
              gui.gui_new_events <- event :: gui.gui_new_events
              
          | Console_message_event _ | Root_console_message_event _
          | User_message_event _ | File_commit_error_event _ | File_warning_event _ ->
              Fifo.put console_messages event;
              if Fifo.length console_messages > !!gui_log_size then
                  ignore (Fifo.take console_messages);
              add_gui_event event
              
        with _ -> ());
      update_events tail
      

(* We should probably only send "update" to the current state of
the info already sent to *)
let next_clean_table = ref (last_time () + 1800)

(* A network can be turned on and off by its option, a command or a GUI: tell
   all the GUIs when it changes, whoever did it *)
let network_states = Hashtbl.create 10

let check_network_states () =
  networks_iter_all (fun n ->
      let enabled = network_is_enabled n in
      let changed =
        try Hashtbl.find network_states n.network_num <> enabled
        with Not_found -> false in
      Hashtbl.replace network_states n.network_num enabled;
      if changed then network_must_update n)

let update_gui_info () =
  with_guis check_gui_user;
  with_guis (fun gui -> send_accounts gui false);
  with_guis (fun gui -> send_restart_pending gui false);
  DriverControlers.check_telnet_users ();
  begin
    if !next_clean_table < last_time () then begin
        next_clean_table := last_time () + 1800;
        let clients = CommonClient.clients_get_all () in
        let servers = CommonServer.servers_get_all () in
        with_guis (fun gui ->
            gui_send gui (CleanTables (clients, servers))  
        );
      end;
  end;
  
  
  
  let nets = ref [] in
  networks_iter_all (fun n -> 
      nets := 
        (n.network_num, List.length (network_connected_servers n)) :: !nets);
     
  let msg = (Client_stats {
        upload_counter = !upload_counter;
        download_counter = !download_counter;
        shared_counter = !shared_counter;
        nshared_files = !nshared_files;
        tcp_upload_rate = !control_upload_rate;
        tcp_download_rate = !control_download_rate;
        udp_upload_rate = !udp_upload_rate;
        udp_download_rate = !udp_download_rate;
        connected_networks = !nets;
        ndownloaded_files = List.length !!done_files;
        ndownloading_files = List.length !!files;
      }) in
  with_guis(fun gui -> 
      gui_send gui msg);       
  check_network_states ();
  let events = List.rev !events_list in
  events_list := [];
  update_events events;
  with_guis (fun gui ->
      connecting_writer gui gui.gui_sock
  )
  
(* The values of the options can have passwords: like in gui_initialize, only
   admins see them *)
let send_option gui oo =
  if oo.option_public || user2_is_admin gui.gui_conn.conn_user.ui_user then
    gui_send gui (P.Options_info [oo])

let install_hooks () = 
  iter_file (fun o ->
      option_hook o (fun _ ->
          with_guis (fun gui ->
              try
                let oo = strings_of_option o in
                send_option gui oo
              with _ -> ())
      ) 
  ) downloads_ini;
  iter_file (fun o ->
      option_hook o (fun _ ->
          with_guis (fun gui ->
              try
                let oo = strings_of_option o in
                send_option gui oo
              with _ -> ())
      ) 
  ) users_ini;
  networks_iter_all (fun r ->
      let prefix = r.network_shortname ^ "-"  in
      List.iter (fun opfile ->
          iter_file (fun o ->
                option_hook o (fun _ ->
                    with_guis (fun gui ->
              try
                let oo = strings_of_option o in
                let oo = { oo with
                    option_name = Printf.sprintf "%s%s" prefix oo.option_name
                  } in
                      send_option gui oo
                    with _ -> ())
                )
          ) opfile)
      r.network_config_file 
      )      

  ;
  
  private_room_ops.op_room_send_message <- (fun s msg ->
      match msg with
        PrivateMessage (c, s) ->
            let ci = client_find c in
            update_client_info ci;  (* send client info before message? *)
            with_guis (fun gui -> gui_send gui (P.MessageFromClient (c, s)))
      | _ -> assert false
  )

let local_gui = ref None
  
let _ =
  add_init_hook (fun _ ->
      if !gui_included then
        add_infinite_timer 0.1 (fun _ ->
            begin
              match !local_gui with
                None -> ()
              | Some gui ->
                  if !gui_reconnected then begin
                      lprintf "close gui ...\n"; 
                      local_gui := None;
                      gui_closed gui () "local"
                    end else
                    (try
                        while true do
                          let m = Fifo.take gui_core_fifo in
                          gui_reader gui m ()
                        done
                      with Fifo.Empty -> ()
                      | e ->
                          lprintf "Exception %s in handle gui message\n"
                            (Printexc2.to_string e); 
                          )
            end;
            if !gui_reconnected then begin
                lprintf "gui_reconnected !\n"; 
                gui_reconnected := false;
                let gui = new_gui binary_gui_send false None GUI in
                gui.gui_result_handler <- binary_result_handler gui;
                local_gui := Some gui;
                ()
              end
        )
  )
  
