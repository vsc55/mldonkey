(* Copyright 2006 MLDonkey project *)
(*
    This client is part of mldonkey.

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

open Printf2
open Md4
open Options
open CommonTypes
open CommonOptions

let log_prefix = "[cUd]"

let lprintf_nl fmt =
  lprintf_nl2 log_prefix fmt

let lprintf_n fmt =
  lprintf2 log_prefix fmt

(*************************************************************************)
(*                         DEFAULTS                                      *)
(*************************************************************************)

let users_ini = create_options_file "users.ini"

let users2_section = file_section users_ini ["Users"] "User accounts on the core (new format)"
let users_section = file_section users_ini ["Users"] "User accounts on the core (old format)"

let admin_group_name = "mldonkey"

let blank_password = Md4_password (Md4.string "")

(* What is saved as MD4 when there is a better hash: no password has this one.
   Without it, a version before 3.3.0 would take the password as empty *)
let no_md4 = Md4.null

let hash_password pass =
  if pass = "" then blank_password
  else Hashed_password (PasswordHash.create pass)

let md4_of_password = function
| Md4_password md4 -> md4
| Hashed_password _ -> no_md4

let admin_user_name = "admin"

(*************************************************************************)
(*                         Names                                         *)
(*************************************************************************)

(* "User" and "user" are the same name: it is shown as it was written when it was
   created. Lower case of a character of two bytes in UTF-8: Latin, Greek and
   Cyrillic letters *)
let lowercase_code c =
  let between a b = c >= a && c <= b in
  let next_of parity = if c land 1 = parity then c + 1 else c in
  if between 0xC0 0xDE && c <> 0xD7 then c + 32
  else if between 0x100 0x12F || between 0x132 0x137 || between 0x14A 0x177 then next_of 0
  else if between 0x139 0x148 || between 0x179 0x17E then next_of 1
  else if c = 0x178 then 0xFF
  else if c = 0x386 then 0x3AC
  else if between 0x388 0x38A then c + 37
  else if c = 0x38C then 0x3CC
  else if between 0x38E 0x38F then c + 63
  else if between 0x391 0x3AB then c + 32
  else if c = 0x3C2 then 0x3C3
  else if between 0x400 0x40F then c + 80
  else if between 0x410 0x42F then c + 32
  else if between 0x460 0x481 || between 0x48A 0x4BF || between 0x4D0 0x52F then next_of 0
  else c

let lowercase_name name =
  let s = Bytes.of_string (Charset.Locale.to_utf8 name) in
  let len = Bytes.length s in
  let rec iter i =
    if i < len then
      let c = Char.code (Bytes.get s i) in
      if c land 0xE0 = 0xC0 && i + 1 < len then begin
          let l = lowercase_code
              (((c land 0x1F) lsl 6) lor (Char.code (Bytes.get s (i+1)) land 0x3F)) in
          Bytes.set s i (Char.chr (0xC0 lor (l lsr 6)));
          Bytes.set s (i+1) (Char.chr (0x80 lor (l land 0x3F)));
          iter (i+2)
        end
      else begin
          if c >= 65 && c <= 90 then Bytes.set s i (Char.chr (c + 32));
          iter (i+1)
        end in
  iter 0;
  Bytes.to_string s

let same_name a b =
  a = b || lowercase_name a = lowercase_name b

(* Before version 3.3.0 there could be a User and a user: then the name must be the
   exact one *)
let find_by_name name_of name list =
  try List.find (fun x -> name_of x = name) list
  with Not_found ->
      let name = lowercase_name name in
      match List.filter (fun x -> lowercase_name (name_of x) = name) list with
      | [x] -> x
      | _ -> raise Not_found

(*************************************************************************)
(*                         GroupOption                                   *)
(*************************************************************************)

module GroupOption = struct

    let value_to_group v =
      match v with
      | Options.Module assocs ->
          let get_value name conv = conv (List.assoc name assocs) in
          let gname =
            try
              get_value "group_name" value_to_string
            with _ -> admin_group_name
          in
          let gadmin =
            try
              get_value "group_admin" value_to_bool
            with _ -> true
          in
          { group_name = gname;
            group_admin = gadmin;
          }

      | _ -> failwith "Options: not a valid group"

    let group_to_value group =
      Options.Module [
        "group_name", string_to_value group.group_name;
        "group_admin", bool_to_value group.group_admin;
      ]

    let t = define_option_class "Groups" value_to_group group_to_value

  end

let grouplist = define_option users2_section ["groups"]
  "The groups that are defined on this core.

group_admin           = Are members of this group MLDonkey admins?
                        Only members of this group can change settings and see uploads.
"
    (list_option GroupOption.t)
    [{
      group_name = admin_group_name;
      group_admin = true;
    }]

(*************************************************************************)
(*                         Group database functions                      *)
(*************************************************************************)

let user2_groups_iter f =
  List.iter f ((List.sort (fun g1 g2 -> compare g1.group_name g2.group_name)) !!grouplist)

let update_group name new_group =
  let other_groups = List.filter (fun g -> g.group_name <> name) !!grouplist in
  grouplist =:=
      match new_group with
      | None -> other_groups
      | Some new_group -> new_group :: other_groups

let user2_group_add name admin =
  let new_group = {
      group_name = name;
      group_admin = admin;
  } in
  update_group name (Some new_group)

let user2_group_remove group =
  update_group group.group_name None

let user2_group_find group =
  find_by_name (fun g -> g.group_name) group !!grouplist

(* in place: users and downloads have the same record *)
let user2_group_rename group name =
  group.group_name <- name

let user2_group_exists group =
  try ignore (user2_group_find group); true with Not_found -> false

(* the name can't be used for another group *)
let user2_group_name_in_use group =
  List.exists (fun g -> same_name g.group_name group) !!grouplist

(* as it was written when the group was created, if it exists *)
let user2_stored_group_name group =
  try (user2_group_find group).group_name with Not_found -> group

let user2_default_group_matches_group dgroup group =
  match dgroup with
    None -> false
  | Some g -> group = g

let user2_group_admin group admin =
  group.group_admin <- admin

(* the exact name: another one doesn't have its rights *)
let admin_group () =
  List.find (fun g -> g.group_name = admin_group_name) !!grouplist

(*************************************************************************)
(*                         UserOption                                    *)
(*************************************************************************)

let default_admin_user = {
  user_name = admin_user_name;
  user_pass = blank_password;
  user_groups = [admin_group ()];
  user_default_group = Some (admin_group ());
  user_mail = "";
  user_commit_dir = "";
  user_max_concurrent_downloads = 0;
  }

module UserOption = struct

    let value_to_user v =
      match v with
        Options.Module assocs ->
          let get_value name conv = conv (List.assoc name assocs) in
          let value_to_md4 v = Md4.of_string (value_to_string v) in
          let uname =
            try
              get_value "user_name" value_to_string
            with _ -> failwith "empty username"
          in          
          let upass =
            let hash = try get_value "user_hash" value_to_string with _ -> "" in
            let md4 = try Some (get_value "user_pass" value_to_md4) with _ -> None in
            match md4 with
            (* also when somebody wrote it by hand to change the password *)
            | Some md4 when md4 <> no_md4 -> Md4_password md4
            | None when hash = "" -> blank_password
            | _ ->
                if PasswordHash.is_valid hash then Hashed_password hash
                else begin
                    lprintf_nl "The password of user %s is not valid, change it with: mlnet -useradd \"%s <password>\"" uname uname;
                    Md4_password no_md4
                  end
          in
          let umail =
            try
              get_value "user_mail" value_to_string
            with _ -> ""
          in
          let ucdir =
            try
              get_value "user_commit_dir" value_to_string
            with _ -> ""
          in
          let umaxdl =
            try
              get_value "user_max_concurrent_downloads" value_to_int
            with _ -> 0
          in
          let ugroups =
            try
              let ugl = get_value "user_groups" (value_to_list value_to_string) in
              let ugl2 = ref ([]: groupdb list) in
              List.iter (fun ug ->
                try
                  let usergroup = user2_group_find ug in
                  if not (List.mem usergroup !ugl2) then
                    ugl2 := !ugl2 @ [usergroup]
                  else
                    lprintf_nl "Removing duplicate group %s from user %s" ug uname
                with Not_found ->
                  lprintf_nl "Removing non-existing group %s from user %s" ug uname
              ) ugl;
              !ugl2
            with Not_found -> [admin_group ()]
          in
          let udgroup =
            try
              match get_value "user_default_group" value_to_stringoption with
                None -> None
              | Some udg ->
                  begin try
                    let g = user2_group_find udg in
                    if List.mem g ugroups then
                      Some g
                    else begin
                      lprintf_nl "User %s is not member of group %s, setting user_default_group to None" uname udg;
                      None
                    end
                  with Not_found ->
                    lprintf_nl "user_default_group %s of user %s does not exist, setting to None" udg uname;
                    None
                  end
            with Not_found -> Some (admin_group ())
          in
          { user_name = uname;
            user_pass = upass;
            user_groups = ugroups;
            user_default_group = udgroup;
            user_mail = umail; 
            user_commit_dir = ucdir; 
            user_max_concurrent_downloads = umaxdl; 
          }

      | _ -> failwith "Options: not a valid user"

    let user_to_value user =
      Options.Module [
        "user_name", string_to_value user.user_name;
        "user_pass", string_to_value (Md4.to_string (md4_of_password user.user_pass));
        "user_hash", string_to_value (match user.user_pass with
          | Md4_password _ -> "" | Hashed_password hash -> hash);
        "user_groups", list_to_value (fun v -> string_to_value v.group_name) user.user_groups;
        "user_default_group", stringoption_to_value (match user.user_default_group with Some g -> Some g.group_name | None -> None);
        "user_mail", string_to_value user.user_mail;
        "user_commit_dir", string_to_value user.user_commit_dir;
        "user_max_concurrent_downloads", int_to_value user.user_max_concurrent_downloads;
      ]

    let t = define_option_class "Users" value_to_user user_to_value

  end

let userlist = define_option users2_section ["users2"]
  "The users that are defined on this core. The default user is
called 'admin', and uses an empty password. To create new users,
login as admin in mldonkey, and use the 'useradd' command.

user_hash                     = The password. In user_pass there is only a password that was set before version 3.3.0,
                                until the next login of the user
user_groups                   = Files belonging to one of these groups can be seen by the user.
user_default_group            = New downloads by this user will belong to this group.
user_commit_dir               = Commit files to <incoming>/<user_commit_dir>
user_mail                     = Address used to sent confirmation mails after comitting a download
user_max_concurrent_downloads = Maximum number of downloads allowed, 0 = unlimited
"
    (list_option UserOption.t) [default_admin_user]


let users = define_option users_section ["users"]
  "Depreciated option, kept for compatibility reasons - used by MLDonkey < 2.7.5"
    (list_option (tuple2_option (string_option, Md4.option)))
    [admin_user_name, md4_of_password blank_password]

(*************************************************************************)
(*                         User database functions                       *)
(*************************************************************************)

let user2_users_iter f =
  List.iter f ((List.sort (fun u1 u2 -> compare u1.user_name u2.user_name)) !!userlist)

(* a copy of everything that users.ini has, to see if it changed *)
let user2_state () =
  let name g = g.group_name in
  List.map (fun u ->
      u.user_name, u.user_pass, List.map name u.user_groups,
      (match u.user_default_group with Some g -> Some (name g) | None -> None),
      u.user_mail, u.user_commit_dir, u.user_max_concurrent_downloads) !!userlist,
  List.map (fun g -> g.group_name, g.group_admin) !!grouplist

let update_user name new_user =
  let other_users = List.filter (fun u -> u.user_name <> name) !!userlist in
  userlist =:=
      match new_user with
      | None -> other_users
      | Some new_user -> new_user :: other_users

let user2_user_add name pass ?(groups = [admin_group_name])
                             ?(default_group = Some admin_group_name)
                             ?(mail = "") ?(commit_dir = "") ?(max_dl = 0) () =
  (* shouldn't we warn admin about already existing user ? *)
  let groups = List.map user2_group_find (List.filter user2_group_exists groups) in
  let default_group =
    match default_group with
      None -> None
    | Some group -> if not (user2_group_exists group) then None else Some (user2_group_find group)
  in
  let new_user = {
      user_name = name;
      user_pass = pass;
      user_groups = groups;
      user_default_group = default_group;
      user_mail = mail;
      user_commit_dir = commit_dir;
      user_max_concurrent_downloads = max_dl;
  } in
  update_user name (Some new_user)

(* How many times the password of a user was changed, or the user removed. A
   session keeps the number it had at the login, and ends when it is another *)
let ended_sessions = Hashtbl.create 13

let user_session user_name =
  try Hashtbl.find ended_sessions user_name with Not_found -> 0

let end_user_sessions user_name =
  Hashtbl.replace ended_sessions user_name (user_session user_name + 1)

let user2_user_remove user =
  end_user_sessions user;
  update_user user None

(* The name is changed in place: downloads and sessions have the same record. All
   the sessions of the user end; the numbers are higher than any of both names *)
let user2_user_rename user name =
  let old_name = user.user_name in
  end_user_sessions old_name;
  Hashtbl.replace ended_sessions name
    (max (user_session old_name) (user_session name + 1));
  user.user_name <- name

let user2_user_find user =
  find_by_name (fun u -> u.user_name) user !!userlist

let user2_user_exists user =
  try ignore (user2_user_find user); true with Not_found -> false

(* the name can't be used for another user *)
let user2_user_name_in_use user =
  List.exists (fun u -> same_name u.user_name user) !!userlist

(* as it was written when the user was created, if it exists *)
let user2_stored_user_name user =
  try (user2_user_find user).user_name with Not_found -> user

(*************************************************************************)
(*               User database functions / passwords                     *)
(*************************************************************************)

let user2_user_password user =
  (user2_user_find user).user_pass

let user2_user_set_password user pass_string =
  end_user_sessions user.user_name;
  user.user_pass <- hash_password pass_string

let has_empty_password user =
  user.user_pass = blank_password

(* The last good password of each user: the web interface gets it with each
   request, and the hash is slow. It is the SHA1 with a secret of this process *)
let good_passwords = Hashtbl.create 13
let good_passwords_secret = PasswordHash.random_bytes 20

let valid_password user pass =
  let user = user2_stored_user_name user in
  try
    let user_pass = user2_user_password user in
    if pass = "" then user_pass = blank_password
    else
      match user_pass with
      | Md4_password md4 -> md4 = Md4.string pass
      | Hashed_password hash ->
          let known = hash, Sha1.string (good_passwords_secret ^ pass) in
          (try Hashtbl.find good_passwords user = known with Not_found -> false) ||
          (PasswordHash.check pass hash &&
            (Hashtbl.replace good_passwords user known; true))
  with Not_found -> false

(* after a good login *)
let update_password_hash user pass =
  let user = user2_user_find user in
  match user.user_pass with
  | Md4_password _ when not (has_empty_password user) ->
      user.user_pass <- hash_password pass;
      lprintf_nl "The password of user %s has a new hash" user.user_name
  | _ -> ()

(* Failed logins, to slow down password guessing: after max_login_failures the
   logins of that user from that IP are refused for a while, even with the right
   password. The delay doubles with each new failure, up to login_max_delay. *)
type login_result =
| Login_accepted
| Login_refused
| Login_blocked of int (* seconds left *)

type login_failures = {
    failures : int;
    blocked_until : int; (* time of the last failure when not blocked *)
  }

let max_login_failures = 5
let login_first_delay = 30
(* failures are forgotten this long after the last one, or its delay *)
let login_failures_period = 3600

let login_failures = Hashtbl.create 13

(* the names of unknown users come from the network: share a few entries among
   them, so that they can't fill the memory *)
let login_failures_key ip user =
  if user2_user_exists user then ip, user, 0
  else ip, "", 1 + (Hashtbl.hash user) land 255

let login_delay failures =
  if failures < max_login_failures then 0
  else
    let doublings = min 20 (failures - max_login_failures) in
    max 0 (min !!login_max_delay (login_first_delay lsl doublings))

let check_login ?(now = BasicSocket.last_time ()) ip user pass =
  let user = user2_stored_user_name user in
  let key = login_failures_key ip user in
  let old = try Hashtbl.find login_failures key
    with Not_found -> { failures = 0; blocked_until = now } in
  let old = if now - old.blocked_until > login_failures_period
    then { failures = 0; blocked_until = now } else old in
  (* never more than the current maximum, also if the clock was set back *)
  let left = min (login_delay old.failures) (old.blocked_until - now) in
  if left > 0 then begin
      lprintf_nl "Too many failed logins of %s from %s, refused for %d seconds"
        (String.escaped (if String.length user > 32 then String.sub user 0 32 else user)) (Ip.to_string ip) left;
      Login_blocked left
    end
  else if valid_password user pass then begin
      Hashtbl.remove login_failures key;
      update_password_hash user pass;
      Login_accepted
    end
  else begin
      if Hashtbl.length login_failures > 1000 then
        Hashtbl.filter_map_inplace (fun _ f ->
            if now - f.blocked_until > login_failures_period then None else Some f)
          login_failures;
      let failures = old.failures + 1 in
      let delay = login_delay failures in
      Hashtbl.replace login_failures key
        { failures = failures; blocked_until = now + delay };
      if delay > 0 then Login_blocked delay else Login_refused
    end

let login_blocked_message seconds =
  Printf.sprintf (Gettext._b "CommonUserDb" "Too many failed logins, try again in %d seconds") seconds

(*************************************************************************)
(*               User database functions                                 *)
(*************************************************************************)

let user2_user_set_mail user mail =
  user.user_mail <- mail

let user2_print_user_dls user =
  let dls = user.user_max_concurrent_downloads in
  if dls = 0 then "unlimited" else string_of_int dls

let user2_user_set_dls user dls =
  user.user_max_concurrent_downloads <- dls

let user2_user_commit_dir user =
  (user2_user_find user).user_commit_dir

(* It can be out of the incoming directories: only for admins *)
let user2_user_set_commit_dir user dir =
  user.user_commit_dir <- dir

let admin_user () =
  try
    List.find (fun u -> u.user_name = admin_user_name) !!userlist
  with Not_found -> default_admin_user

(*************************************************************************)
(*                         User/Group database functions                 *)
(*************************************************************************)

let sort_groups_by_name gl =
  List.sort (fun g1 g2 -> compare g1.group_name g2.group_name) gl

let user2_user_groups_iter user f =
  List.iter f (sort_groups_by_name user.user_groups)

let user2_print_user_groups sep user =
  String.concat sep (List.map (fun g -> g.group_name) (sort_groups_by_name user.user_groups))

let user2_print_group group =
  match group with
    None -> "none"
  | Some group -> group.group_name

let user2_print_user_default_group user =
  user2_print_group user.user_default_group

let user2_user_set_default_group user group =
  user.user_default_group <- group

let user2_user_add_group user group =
  user.user_groups <- group :: user.user_groups

let user2_user_remove_group user group =
  user.user_groups <- List.filter ((<>) group) user.user_groups

let user2_num_group_members group =
  let counter = ref 0 in
  user2_users_iter (fun u ->
    user2_user_groups_iter u (fun g ->
      if g = group then incr counter));
  !counter

(*************************************************************************)
(*                         Access rights                                 *)
(*************************************************************************)

let user2_is_admin user =
  user = admin_user () ||
  List.exists (fun groupname ->
    try
      groupname.group_admin
    with Not_found -> false)
  user.user_groups

(* could be expanded later *)
let user2_can_view_uploads user =
  user2_is_admin user

let user2_can_view_file user file_owner file_group =
  user2_is_admin user || user = file_owner ||
  (match file_group with
  | None -> false
  | Some file_group -> List.mem file_group user.user_groups)

(*************************************************************************)
(*                         Hooks                                         *)
(*************************************************************************)

let _ =
  set_after_load_hook users_ini (fun _ ->
    (* the exact name: old files can have a User and a user *)
    let user_exists name = List.exists (fun u -> u.user_name = name) !!userlist in
    List.iter (fun (user,pass) ->
      if not (user_exists user) then begin
        user2_user_add user (Md4_password pass) ();
        lprintf_nl "converted user %s to new format" user
      end) !!users;
(* clean !!users to avoid saving users more than once *)
    users =:= [];
(* Security and default checks 
   - user "admin" must exist, it has hard-coded admin rights independent of group membership
   - group "mldonkey" must exist and must have admin status *)
    if not (user_exists admin_user_name) then
      begin
        user2_user_add admin_user_name blank_password ();
        lprintf_nl "SECURITY INFO: user 'admin' has to be present, creating with empty password..."
      end;
    begin
      try
        let g = admin_group () in
        if not g.group_admin then
          begin
            user2_group_admin g true;
            lprintf_nl "SECURITY INFO: group 'mldonkey' must have admin status, updating..."
          end
      with Not_found ->
        user2_group_add admin_group_name true;
        lprintf_nl "SECURITY INFO: group 'mldonkey' has to be present, creating with admin rights..."
    end
  );

(* This code provides backward-compatibility for older MLDonkey clients *)
(* reading new user db and copying the values into old user db !!users *)
  set_before_save_hook users_ini (fun _ ->
    user2_users_iter (fun user ->
        users =:= (user.user_name, md4_of_password user.user_pass) :: !!users
    )
  );
(* clean !!users to avoid saving users more than once *)
  set_after_save_hook users_ini (fun _ -> users =:= [])

let _ =
  Heap.add_memstat "CommonUserDb" (fun level buf ->
      Printf.bprintf buf "  grouplist: %d\n" (List.length !!grouplist);
      if level > 0 then
        List.iter (fun g -> Printf.bprintf buf "    group %s\n" g.group_name) !!grouplist;
      Printf.bprintf buf "  userlist: %d\n" (List.length !!userlist);
      if level > 0 then
        List.iter (fun u -> Printf.bprintf buf "    user %s\n" u.user_name) !!userlist;
  )

(* GUI user list *)
let ui_users = ref []

let find_ui_user user =
  let rec iter list =
    match list with
      [] ->
        let u = {
            ui_user = user2_user_find user;
            ui_user_searches = [];
            ui_last_search = None;
            ui_last_results = [];
            ui_http_conn = None;
          } in
        ui_users := u :: !ui_users;
        u
    | u :: tail ->
        if u.ui_user = user2_user_find user then u else iter tail
  in
  iter !ui_users

(* A session can last longer than its user. Update the user of a session, whose
   groups can have changed; None if it was removed, or its password changed in
   another session. [session] is the user_session of the login *)
let refresh_ui_user session ui_user =
  let user_name = ui_user.ui_user.user_name in
  if session <> user_session user_name then None
  else
    try Some (find_ui_user user_name)
    with Not_found -> None

let _ =
(* these functions are called before ini files are read
   user "admin" is always needed in !!users, so create a
   dummy here which is replaced during start-up with the
   admin user read from users.ini *)
  update_user admin_user_name (Some default_admin_user);
  ignore (find_ui_user admin_user_name)
