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

(* Users and groups for the GUIs: messages 61, 62 and 69 to 78 of GuiProto *)

open Options
open CommonTypes
open CommonFile
open CommonUserDb
open GuiProto

exception Refused of account_result * string

let refuse result fmt =
  Printf.ksprintf (fun text -> raise (Refused (result, text))) fmt

(*************************************************************************)
(*                         Messages of the core                          *)
(*************************************************************************)

let is_built_in_user u = u.user_name = admin_user_name
let is_built_in_group g = g.group_name = admin_group_name

(* what [user] can see; the count of downloads is slow *)
let accounts ?(downloads = true) user =
  let admin = user2_is_admin user in
  let account u = {
      acc_name = u.user_name;
      acc_admin = user2_is_admin u;
      acc_built_in = is_built_in_user u;
      acc_fields = {
        acc_groups = List.map (fun g -> g.group_name) (sort_groups_by_name u.user_groups);
        acc_default_group = (match u.user_default_group with
          | None -> "" | Some g -> g.group_name);
        acc_mail = u.user_mail;
        acc_commit_dir = u.user_commit_dir;
        acc_max_downloads = u.user_max_concurrent_downloads;
      };
      acc_downloads = if downloads then user2_num_user_dls u else 0;
    } in
  let group g = {
      accg_name = g.group_name;
      accg_admin = g.group_admin;
      accg_built_in = is_built_in_group g;
      accg_members = if admin then user2_num_group_members g else -1;
      accg_downloads =
        if not admin then -1 else if downloads then user2_num_group_dls g else 0;
    } in
  let users = ref [] in
  if admin then user2_users_iter (fun u -> users := account u :: !users)
  else users := [account user];
  let groups = ref [] in
  let add_group g = groups := group g :: !groups in
  if admin then user2_groups_iter add_group else user2_user_groups_iter user add_group;
  { accs_can_manage = admin;
    accs_own_name = user.user_name;
    accs_users = List.rev !users;
    accs_groups = List.rev !groups }

(*************************************************************************)
(*                         Values of the requests                        *)
(*************************************************************************)

let no_control_chars s =
  let ok = ref true in
  String.iter (fun c -> if c < ' ' || c = '\127' then ok := false) s;
  !ok

(* Without the characters that can't be written in a command, nor in a login of
   the web interface. An old name can have them, only the new ones are checked *)
let valid_name name =
  let len = String.length name in
  len > 0 && len <= 64 && Charset.is_utf8 name && no_control_chars name &&
  not (List.exists (String.contains name) ['"'; '\''; '\\'; ':']) &&
  name.[0] <> ' ' && name.[len-1] <> ' '

let check_user_name name =
  if not (valid_name name) then
    refuse Acc_user_name_invalid "The name of the user is not valid"

(* the commands use none for no group *)
let check_group_name name =
  if not (valid_name name) || String.lowercase name = "none" then
    refuse Acc_group_name_invalid "The name of the group is not valid"

let check_password password =
  let len = String.length password in
  if len = 0 || len > 256 || not (no_control_chars password) then
    refuse Acc_password_invalid "The password is empty or not valid"

let find_user name =
  try user2_user_find name
  with Not_found -> refuse Acc_no_user "User %s does not exist" name

let find_group name =
  try user2_group_find name
  with Not_found -> refuse Acc_no_group "Group %s does not exist" name

let is_same x = function Some y -> x == y | None -> false

(* [user] is the one that gets the name: only the upper case can change *)
let check_new_user ?user name =
  if List.exists (fun u -> not (is_same u user) && same_name u.user_name name) !!userlist then
    refuse Acc_user_exists "User %s already exists" name;
  check_user_name name

let check_new_group ?group name =
  if List.exists (fun g -> not (is_same g group) && same_name g.group_name name) !!grouplist then
    refuse Acc_group_exists "Group %s already exists" name;
  check_group_name name

(* groups, and default group, of the fields of a request *)
let find_groups fields =
  let groups = List.fold_left (fun groups name ->
      let g = find_group name in
      if List.memq g groups then groups else g :: groups) [] fields.acc_groups in
  let default_group =
    if fields.acc_default_group = "" then None
    else
      let g = find_group fields.acc_default_group in
      if not (List.memq g groups) then
        refuse Acc_default_group_invalid "The user is not a member of the default group %s"
          g.group_name;
      Some g in
  List.rev groups, default_group

(* the current values of [user] are not checked *)
let check_values ?user fields =
  let is_new value current =
    match user with None -> true | Some u -> not (current u = value) in
  if is_new fields.acc_mail (fun u -> u.user_mail)
    && not (Mailer.valid_address fields.acc_mail) then
    refuse Acc_value_invalid "The mail address is not valid";
  if is_new fields.acc_commit_dir (fun u -> u.user_commit_dir)
    && not (no_control_chars fields.acc_commit_dir) then
    refuse Acc_value_invalid "The commit directory is not valid";
  if fields.acc_max_downloads < 0 then
    refuse Acc_value_invalid "The maximum number of downloads is not valid"

(*************************************************************************)
(*                         Downloads                                     *)
(*************************************************************************)

(* also the ones that are finished *)
let with_files f =
  List.iter f !!CommonComplexOptions.files;
  List.iter f !!CommonComplexOptions.done_files

let owned_by user file = file_owner file == user || file_owner file = user

(* The downloads of [user] in a group that the user left go to the default group *)
let update_groups_of_files user =
  let changed = ref false in
  with_files (fun file ->
      if owned_by user file then
        match file_group file with
        | Some g when not (List.mem g user.user_groups) ->
            set_file_group file user.user_default_group;
            file_must_update file;
            changed := true
        | _ -> ());
  !changed

let give_files user new_owner =
  let files = ref [] in
  with_files (fun file -> if owned_by user file then files := file :: !files);
  List.iter (fun file ->
      set_file_owner file new_owner;
      file_must_update file) !files;
  ignore (update_groups_of_files new_owner)

(*************************************************************************)
(*                         Requests                                      *)
(*************************************************************************)

(* The changes are saved at once: until the next save of all the options, a crash
   would bring back a removed user, or an old password. The files of the downloads
   have the names of users and groups. *)
let save files =
  !CommonComplexOptions.allow_saving_ini_files
  && !DriverInteractive.initialization_completed
  && (let users = try_save_with_help_private users_ini in
      let files = not files || try_save_with_help_private CommonOptions.files_ini in
      users && files)

(* What users who are not admins can change of themselves; they can also leave
   groups *)
let check_own_edit user fields =
  let is_member name =
    try List.memq (user2_group_find name) user.user_groups with Not_found -> false in
  if not (List.for_all is_member fields.acc_groups)
  then refuse Acc_no_permission "You are not allowed to join a group";
  if fields.acc_default_group <> ""
    && not (is_member fields.acc_default_group)
  then refuse Acc_default_group_invalid "You are not a member of the default group";
  if fields.acc_max_downloads <> user.user_max_concurrent_downloads then
    refuse Acc_no_permission "You are not allowed to change the maximum number of downloads";
  if Charset.Locale.to_utf8 user.user_commit_dir <> fields.acc_commit_dir
    && not (safe_commit_dir fields.acc_commit_dir) then
    refuse Acc_value_invalid "The commit directory must be inside of the incoming directory"

(* Do a request of the user [me], connected from [ip]. The result is a text, and if
   the names in the downloads changed *)
let execute me ip request =
  let admin = user2_is_admin me in
  let is_me name = user2_stored_user_name name = me.user_name in
  let only_admins what =
    if not admin then refuse Acc_no_permission "You are not allowed to %s" what in
  match request with
  | Account_add (name, password, fields) ->
      only_admins "add users";
      check_new_user name;
      check_password password;
      let groups, default_group = find_groups fields in
      check_values fields;
      let group_name g = g.group_name in
      user2_user_add name (hash_password password)
        ~groups:(List.map group_name groups)
        ~default_group:(match default_group with
          | None -> None | Some g -> Some (group_name g))
        ~mail:fields.acc_mail ~commit_dir:fields.acc_commit_dir
        ~max_dl:fields.acc_max_downloads ();
      Printf.sprintf "User %s added" name, false

  | Account_edit (name, fields) ->
      if not (is_me name) then only_admins "change other users";
      let user = if is_me name then me else find_user name in
      if not admin then check_own_edit user fields;
      let groups, default_group = find_groups fields in
      check_values ~user fields;
      user.user_groups <- groups;
      user2_user_set_default_group user default_group;
      user2_user_set_mail user fields.acc_mail;
      user2_user_set_commit_dir user fields.acc_commit_dir;
      user2_user_set_dls user fields.acc_max_downloads;
      let files_changed = update_groups_of_files user in
      Printf.sprintf "User %s changed" name, files_changed

  | Account_password (name, current, password) ->
      if not (is_me name) then only_admins "change the password of other users";
      let user = if is_me name then me else find_user name in
      check_password password;
      if is_me name then begin
          match check_login ip user.user_name current with
          | Login_accepted -> ()
          | Login_refused -> refuse Acc_password_wrong "The current password is wrong"
          | Login_blocked seconds ->
              refuse Acc_too_many_passwords "%s" (login_blocked_message seconds)
        end;
      user2_user_set_password user password;
      Printf.sprintf "Password of user %s changed" name, false

  | Account_rename (name, new_name) ->
      only_admins "rename users";
      let user = find_user name in
      if is_built_in_user user then
        refuse Acc_user_fixed "User %s can not be renamed" name;
      if user.user_name <> new_name then begin
          check_new_user ~user new_name;
          user2_user_rename user new_name;
          with_files (fun file -> if owned_by user file then file_must_update file)
        end;
      Printf.sprintf "User %s is now %s" name new_name, true

  | Account_delete (name, new_owner) ->
      only_admins "remove users";
      if is_me name then refuse Acc_user_fixed "You can not remove yourself";
      let user = find_user name in
      if is_built_in_user user then
        refuse Acc_user_fixed "User %s can not be removed" name;
      if new_owner = "" then begin
          let n = user2_num_user_dls user in
          if n <> 0 then
            refuse Acc_user_has_downloads "User %s has %d downloads, can not delete" name n
        end
      else begin
          let new_owner =
            try find_user new_owner with Refused _ ->
                refuse Acc_value_invalid "The new owner %s does not exist" new_owner in
          if new_owner == user then
            refuse Acc_value_invalid "The new owner is the same user";
          give_files user new_owner
        end;
      user2_user_remove user.user_name;
      Printf.sprintf "User %s removed" name, new_owner <> ""

  | Account_group_add (name, group_admin) ->
      only_admins "add groups";
      check_new_group name;
      user2_group_add name group_admin;
      Printf.sprintf "Group %s added" name, false

  | Account_group_edit (name, group_admin) ->
      only_admins "change groups";
      let group = find_group name in
      if is_built_in_group group then
        refuse Acc_group_fixed "Group %s can not be changed" name;
      user2_group_admin group group_admin;
      Printf.sprintf "Group %s changed" name, false

  | Account_group_delete name ->
      only_admins "remove groups";
      let group = find_group name in
      if is_built_in_group group then
        refuse Acc_group_fixed "Group %s can not be removed" name;
      let members = user2_num_group_members group in
      let downloads = user2_num_group_dls group in
      if members <> 0 || downloads <> 0 then
        refuse Acc_group_in_use "Group %s has %d members and %d downloads, can not delete"
          name members downloads;
      user2_group_remove group;
      Printf.sprintf "Group %s removed" name, false

  | Account_group_rename (name, new_name) ->
      only_admins "rename groups";
      let group = find_group name in
      if is_built_in_group group then
        refuse Acc_group_fixed "Group %s can not be renamed" name;
      if group.group_name <> new_name then begin
          check_new_group ~group new_name;
          user2_group_rename group new_name;
          with_files (fun file ->
              if file_group file = Some group then file_must_update file)
        end;
      Printf.sprintf "Group %s is now %s" name new_name, true

(* as it was before the request *)
let stored_name_of_request = function
  | Account_add (name, _, _) | Account_edit (name, _) | Account_password (name, _, _)
  | Account_rename (name, _) | Account_delete (name, _) -> user2_stored_user_name name
  | Account_group_add (name, _) | Account_group_edit (name, _) | Account_group_delete name
  | Account_group_rename (name, _) -> user2_stored_group_name name

let answer me ip num opcode request =
  let name = stored_name_of_request request in
  let result, text =
    try
      let text, files = execute me ip request in
      if save files then Acc_done, text
      else Acc_not_saved, text ^ ", but it could not be saved: it will be lost if the core stops"
    with
    | Refused (result, text) -> result, text
    | e -> Acc_other, Printf.sprintf "Failure: %s" (Printexc2.to_string e) in
  { accr_request = num; accr_opcode = opcode; accr_result = result;
    accr_name = name; accr_text = text }
