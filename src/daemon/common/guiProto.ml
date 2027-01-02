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

open CommonTypes
open GuiTypes
    
exception UnsupportedGuiMessage
let verbose_gui_decoding = ref false
  

type gift_command = 
  GiftCommand of string * string option * gift_command list
  
let gui_extension_poll = 1
  
let to_gui_last_opcode = 69
let from_gui_last_opcode = 85
let best_gui_version = 46
  
(* I will try to report all changes to the protocol here: send me patches
if I don't !

Version 27: 
  GUI -> Core: message 4 [RESULT_INFO]
    Field result_md4 (16 bytes) has been replaced by result_uids (string list)
    A new Field result_time (4 bytes) has been added.
  Core -> GUI: In message 4 [RESULT_INFO], for protocols < 27, the MD4 sent
     is now invalid (filled with zeroes). Don't use it !
  GUI -> Core: new message [INTERESTED_IN_SOURCES]
    By sending (INTERESTED_IN_SOURCES interestedp), a GUI can declare
     whether it wants or not to receive information on sources.

Version 31:
  Core -> GUI: message 52 [FILE_INFO]
    Field file_uids is now encoded (string list) for protocol > 30
  Core -> GUI: message 48 [SHARED_FILE_INFO]
    Field shared_id (md4 - 16 bytes) has been replaced by shared_uids (string list)
    For protocols < 31, the MD4 sent is now invalid (filled with zeroes). Don't use it !

Version 32:
  Core -> GUI: message 52 [FILE_INFO]
    Field file_format now includes OGG files (as per OggDS, theora
    video and vorbis audio).
    'OGG' is used for files using the Ogg bitstream specification.
    See commonTypes.ml 'ogg_stream_info' for further details as well as
    guiEncoding.ml .
  GUI -> Core: message 66 [SERVER_RENAME]
  GUI -> Core: message 67 [SERVER_SET_PREFERRED]

Version 33:
  CORE -> GUI: message 15 [CLIENT_INFO] encoding and decoding of the field client_release 

Version 42:
  Core -> GUI: message 47 [BAD_PASSWORD]
    New field (int32): 0 if the login or password is wrong, otherwise the number
    of seconds during which logins are refused after too many failures, even
    with the right password. For protocols < 42 the message is still empty, and
    a message 19 [CONSOLE] with a text is sent before it in the second case.

Version 43:
  Core -> GUI: new message 60 [REQUEST_REFUSED]
    A request of the GUI was not done. At most one for each request, and none
    for the commands (message 29). Fields:
      opcode of the request, as the GUI sent it (int16)
      reason (int16): 0 other, 1 the user has no permission, 2 the option can't
        be changed while the core runs, 3 invalid value of an option. There can
        be more in the future: show the text.
      number of the download, server, network or client of the request, or -1
        (int32)
      name of the option, if the request was about only one, or "" (string)
      text for the user, in English (string)
    New fields can only be added at the end. The same text is also sent before
    it, for all the versions, in a message 19 [CONSOLE].
    A user without rights gets the same answer for a download that doesn't exist
    and for one of another user.
    Not sent for messages 49, 57 and 58, that are ignored without an answer, nor
    for errors in message 8 [URL].

Version 44: users and groups. Integers are int32 if nothing else is said.
  GUI -> Core: message 69 [GET_ACCOUNTS], without fields. The answer is a message
    61, and from then on there is another one after each change of a user or group.
  GUI -> Core: requests. All of them start with a number, chosen by the GUI
    70 [ACCOUNT_ADD]: name, password, groups (string list), default group ("" is
      none), mail, commit directory (strings), maximum number of downloads (0 is
      without a limit)
    71 [ACCOUNT_EDIT]: name, and the fields of 70 after the password. All of them
      change, or none. Users who are not admins can only change their own mail:
      the other fields have to be the current ones
    72 [ACCOUNT_PASSWORD]: name, current password, new password (strings). The
      current one is only checked if it is the user of the connection
    73 [ACCOUNT_RENAME]: name, new name
    74 [ACCOUNT_DELETE]: name, new owner of the downloads ("" is none)
    75 [ACCOUNT_GROUP_ADD]: name, its members are admins (bool)
    76 [ACCOUNT_GROUP_EDIT]: name, its members are admins (bool)
    77 [ACCOUNT_GROUP_DELETE]: name
    78 [ACCOUNT_GROUP_RENAME]: name, new name
  Core -> GUI: new message 61 [ACCOUNTS]. Always complete. Fields:
      the user of the connection can manage users and groups (bool)
      name of the user of the connection (string)
      list of users: name (string), is an admin (bool), built in (bool), groups
        (string list), default group, mail, commit directory (strings), maximum
        number of downloads, number of downloads
      list of groups: name (string), its members are admins (bool), built in
        (bool), number of members, number of downloads
    A user who is not an admin only gets their own entry and their own groups,
    with -1 as members and downloads of the groups. A change of the number of
    downloads is not a reason to send it.
  Core -> GUI: new message 62 [ACCOUNT_RESULT]. One for each of 70 to 78, before
    the message 61 with the change. There is no message 60 or 19 for them. Fields:
      number of the request
      its opcode (int16)
      result (int16): see account_results. There can be more in the future: show
        the text.
      name of the user or group of the request (string)
      text for the user, in English (string)
  "User" and "user" are the same name, also in the logins: the core always sends it
  as it was written when it was created or renamed.
  The session that sent the request never ends because of it. The other ones of
  the user end after a new password or name.

Version 45:
  Core -> GUI: messages 36 [ADD_SECTION_OPTION] and 38 [ADD_PLUGIN_OPTION]
    New field at the end (int8), always sent: 0 if the option is available, 1 if
      it is not because it needs a network that this core was built without. There
      can be more in the future: any other number is an option that is not
      available. It doesn't change while the core runs. An option that is in both
      messages has the same number. These options are off, and the answer to a
      request that turns one on is a message 60, as before.

Version 46: integers are int32 if nothing else is said.
  Core -> GUI: message 48 [SHARED_FILE_INFO]
    The list of uids can have one more at the end: urn:sha256: and 64 hexadecimal
      digits in lower case. Without it, the core does not know it: it is computed
      once for each file, in the background, and it can be turned off. The torrents
      do not have it.
    It is also sent without a request, complete, when that SHA-256 is known.
  Core -> GUI: message 35 [SHARED_FILE_UNSHARED]
    Until now it was never sent. The file with this number is not shared anymore: it
      was removed, or its contents have changed. The new ones have another number.
      The GUI can get it for a number that it does not know.
  Core -> GUI: messages 36 [ADD_SECTION_OPTION] and 38 [ADD_PLUGIN_OPTION]
    New field at the end (int8), always sent: 1 if the core only reads the option
      when it starts, so a new value waits for a restart, and 0 if not.
  Core -> GUI: new message 63 [RESTART_PENDING]. The message 63 of the GUI is
    another one. Only for admins. Fields:
      list (int16 with the number of elements) of the options that wait for a
        restart: name as in 36 and 38, value in use, new value (strings)
    Always complete: an empty list means that nothing waits. It is sent after the
    login, after all the messages 36 and 38 and also if it is empty, and each time
    that it changes. The message 1 with the new value of the option goes before. An
    option that gets its old value again leaves the list.
  GUI -> Core: message 79 [GET_SYSTEM], without fields. The answer is a 64.
  GUI -> Core: message 80 [GET_DISKS], without fields. The answer is a 65, that can
    take 10 seconds.
    Both are only for admins: the others get a message 60 with reason 1 and number -1.
  Core -> GUI: new message 64 [SYSTEM]. The core and its computer now. What the core
    can't know is -1. New fields can only be added at the end. Fields:
      seconds since the core started, and since the computer started (two int32)
      system (string), "" if it is not known
      number of processors
      milliseconds of a clock that only goes forward (int64)
      milliseconds of processor that the core has used since it started (int64)
      milliseconds that all the processors have worked since the computer started
        (int64)
      load of 1, 5 and 15 minutes, by 100 (three int32)
      bytes of memory of the core (int64)
      bytes of memory of the computer: total and available (two int64)
      open connections, and their maximum (two int32)
    There are no percentages: the GUI subtracts two answers.
  Core -> GUI: new message 65 [DISKS]. Fields:
      list (int16 with the number of elements) of the directories of the core:
        path (string)
        use (int16): 0 downloads, 1 finished, 2 settings, 3 log
        number of its disk: two directories with the same one are in the same disk.
          It is only valid in this message
        total and free bytes (two int64), -1 if the disk does not answer
  GUI -> Core: message 81 [GET_TRACKERS]: number of a download. The answer is a 66. A
    user who can't see it gets a message 60 with reason 1, also if it doesn't exist.
  Core -> GUI: new message 66 [TRACKERS]. What is not known is -1. Fields:
      number of the download
      result (int16): 0 right, 1 it is not a torrent, and the list is empty
      list (int16 with the number of elements) of the trackers:
        address (string), and if it is complete (int8): 1 yes, 0 only protocol, host
          and port. The rest can have the personal key of the owner of the download:
          only the owner and the admins get it
        state (int16): see tracker_states
        why the last request failed (int16): see tracker_errors, and its text (string,
          or ""). The users who don't get the complete address don't get the text of the
          tracker either
        failures in a row
        seconds since the last answer, and until the next request, 0 if it can be now
        seeds, clients that are not complete, and times completed, as the tracker says
        addresses of clients in the last answer
      There can be more states and reasons in the future.
  GUI -> Core: message 85 [GET_TORRENT_FILE]. The answer is a 69. Fields:
      kind (int16): 0 a download, 1 a shared file
      its number (int32)
    Only for the owner of the download and the admins, and for the shared files only
      for the admins. The others get a message 60 with reason 1 and the number, also if
      it doesn't exist.
  Core -> GUI: new message 69 [TORRENT_FILE]. Only as an answer. Fields:
      kind (int16) and number (int32) of the request
      result (int16): 0 right, 1 it doesn't exist or is not of BitTorrent, 2 there is
        no .torrent yet (a magnet link that is still asking for it), 3 it can't be read
        from the disk, 4 it is bigger than 8 MB
      and only with the result 0:
        private (int8): 1 yes. The address of its tracker can have the key of the user
        name of the file (string), without directory
        length of the file (int32), and its bytes, without any change

  *)
  
  
type from_gui =
(* These two messages are protocol independant: they MUST be sent to
  establish the connection. *)
| GuiProtocol of int
| Password of string * string
  
| ConnectMore_query
| CleanOldServers
| KillServer
| ExtendedSearch of int * extend_search
| Search_query of query_entry search_request
| Download_query of string list * int * bool (* forced ? *)
| Url of string
| RemoveServer_query of int
| SaveOptions_query of (string * string) list (* options *)
| RemoveDownload_query of int
| ServerUsers_query of int
| SaveFile of int * string
| AddClientFriend of int
| AddUserFriend of int
| RemoveFriend of int
| RemoveAllFriends
| FindFriend of string
| ViewUsers of int
| ConnectAll of int
| ConnectServer of int
| DisconnectServer of int
| SwitchDownload of int * bool
| VerifyAllChunks of int
| QueryFormat of int
| ModifyMp3Tags of int * Mp3tag.Id3v1.tag
| CloseSearch of int * bool
| SetOption of string * string
| Command of string
| Preview of int
| ConnectFriend of int  
| GetServer_users of int
| GetClient_files of int
| GetFile_locations of int
| GetServer_info of int
| GetClient_info of int
| GetFile_info of int
| GetUser_info of int
| SendMessage of int * room_message
| EnableNetwork of int * bool
| BrowseUser of int
| AddServer_query of int * Ip.t * int

| ConnectClient of int
| DisconnectClient of int
  
(* New messages from protocol 3 *)
| GuiExtensions of (int * bool) list
| GetConnectedServers
| GetDownloadFiles
| GetDownloadedFiles
| MessageToClient of int * string
| SetRoomState of int * room_state
  
(* New messages from protocol 4  *)
| RefreshUploadStats
  
| SetFilePriority of int * int

| RenameFile of int * string
| GetUploaders
| GetPending
| GetSearches
| GetSearch of int

(* This message must be sent only to increase or decrease the protocol version
on some messages in the range accepted by the core, ie between 0 and the 
version sent in the CoreProtocol message. For other messages, the core uses
the mininum of the versions in the CoreProtocol and GuiProtocol messages.

If a GUI expects to use a special version for a message, and the version is
not supported by the core (greater than the CoreProtocol version), the GUI
should disconnect as the core will not be able to correctly encode or decode
the messages (it will use the version specified in CoreProtocol instead
 of the one expected by the GUI).
*)
  
| MessageVersions of (int * (* from gui ? *) bool * int) list

  
| GiftAttach of string * string * string
| GiftStats  

| NetworkMessage of int * string

(* Understood by core protocol 27 *)
| InterestedInSources of bool 
| GetVersion

(* Understood by core protocol 32 *)
| ServerRename of (int * string)
| ServerSetPreferred of (int * bool)
| GetStats of int

(* Understood by core protocol 44 *)
| GetAccounts
| Account_request of int * account_request

(* Understood by core protocol 46 *)
| GetSystem
| GetDisks
| GetTrackers of int
| GetTorrentFile of int * int (* 0 download, 1 shared file; its number *)

and account_request =
| Account_add of string * string * account_fields (* name, password *)
| Account_edit of string * account_fields
| Account_password of string * string * string (* name, current, new *)
| Account_rename of string * string
| Account_delete of string * string (* name, new owner of its downloads or "" *)
| Account_group_add of string * bool
| Account_group_edit of string * bool
| Account_group_delete of string
| Account_group_rename of string * string

and account_fields = {
    acc_groups : string list;
    acc_default_group : string; (* or "" *)
    acc_mail : string;
    acc_commit_dir : string;
    acc_max_downloads : int; (* 0: without a limit *)
  }

type account = {
    acc_name : string;
    acc_admin : bool;
    acc_built_in : bool;
    acc_fields : account_fields;
    acc_downloads : int;
  }

type account_group = {
    accg_name : string;
    accg_admin : bool;
    accg_built_in : bool;
    accg_members : int; (* -1: unknown *)
    accg_downloads : int; (* -1: unknown *)
  }

type accounts = {
    accs_can_manage : bool;
    accs_own_name : string;
    accs_users : account list;
    accs_groups : account_group list;
  }

type account_result =
| Acc_done
| Acc_other
| Acc_no_permission
| Acc_user_exists
| Acc_no_user
| Acc_user_name_invalid
| Acc_password_invalid
| Acc_password_wrong
| Acc_user_fixed (* the admin, or their own user when deleting *)
| Acc_user_has_downloads
| Acc_no_group
| Acc_group_exists
| Acc_group_name_invalid
| Acc_group_in_use
| Acc_group_fixed (* the group of the admins *)
| Acc_default_group_invalid (* it is not one of the groups of the user *)
| Acc_value_invalid
| Acc_too_many_passwords
| Acc_not_saved (* done, but it is not in users.ini *)

(* numbers in message 62: they can't change *)
let account_results = [
    Acc_done, 0; Acc_other, 1; Acc_no_permission, 2; Acc_user_exists, 3;
    Acc_no_user, 4; Acc_user_name_invalid, 5; Acc_password_invalid, 6;
    Acc_password_wrong, 7; Acc_user_fixed, 8; Acc_user_has_downloads, 9;
    Acc_no_group, 10; Acc_group_exists, 11; Acc_group_name_invalid, 12;
    Acc_group_in_use, 13; Acc_group_fixed, 14; Acc_default_group_invalid, 15;
    Acc_value_invalid, 16; Acc_too_many_passwords, 17; Acc_not_saved, 18;
  ]

type account_answer = {
    accr_request : int;
    accr_opcode : int;
    accr_result : account_result;
    accr_name : string;
    accr_text : string;
  }

(* numbers in message 66: they can't change. The reason of a certificate that is
   not accepted is in the text, with the error 7. 7 is only used since 3.4.0 *)
let tracker_states = [
    Tracker_in_use, 0; Trackers_off, 1; Tracker_https, 2; Tracker_unsupported, 3;
    Tracker_failed, 4; Tracker_given_up, 5; Tracker_aside, 6;
    Tracker_bad_certificate, 7;
  ]

let tracker_errors = [
    Tracker_no_error, 0; Tracker_no_host, 1; Tracker_no_connection, 2;
    Tracker_http_error, 3; Tracker_empty_answer, 4; Tracker_wrong_answer, 5;
    Tracker_refused, 6; Tracker_other_error, 7;
  ]

(* message 64: see version 46 above *)
type system_state = {
    st_uptime : int;
    st_host_uptime : int;
    st_system : string;
    st_processors : int;
    st_clock : int64;
    st_cpu : int64;
    st_host_cpu : int64;
    st_load : int * int * int;
    st_memory : int64;
    st_host_memory : int64;
    st_host_available : int64;
    st_connections : int;
    st_max_connections : int;
  }

type disk = {
    dk_directory : string;
    dk_use : int; (* 0 downloads, 1 finished, 2 settings, 3 log *)
    dk_disk : int;
    dk_total : int64;
    dk_free : int64;
  }

(* they have passwords, or can have them (the options in 10 and 28, the commands
   in 29): their content is never in the log *)
let secret_from_gui_opcodes = [5; 10; 28; 29; 52; 70; 72]

type refusal_reason =
| Refused_other
| Refused_no_permission
| Refused_option_fixed  (* it can't be changed while the core runs *)
| Refused_option_value

type refusal = {
    refused_opcode : int; (* of the request *)
    refused_reason : refusal_reason;
    refused_num : int; (* of the download, server, network or client, or -1 *)
    refused_option : string;
    refused_text : string;
  }

type to_gui =
(* This message is the first message sent by the core *)
| CoreProtocol of int * int * int
  
| Options_info of Options.option_info list (*  options *)
| DefineSearches of (string * CommonTypes.query_entry) list

| Result_info of result_info
  
| Search_result of int * int * (result_info option)
| Search_waiting of int * int
  
| File_info of file_info
| File_downloaded of int * int64 * float * int
| File_add_source of int * int
| File_update_availability of int * int * string
| File_remove_source of int * int
  
| Server_busy of int * int64 * int64
| Server_user of int * int
| Server_state of int * host_state
| Server_info of server_info
  
| Client_info of client_info
| Client_state of int * host_state
| Client_friend of int * client_type
| Client_file of int * string * int

| Console of string

| Network_info of network_info
| User_info of user_info

| Room_info of room_info
| Room_message of int * room_message
| Room_add_user of int * int
  
| Client_stats of client_stats

(* New messages from protocol 3 *)
| ConnectedServers of server_info list
| DownloadFiles of file_info list
| DownloadedFiles of file_info list
| MessageFromClient of int * string

(* New message for protocol 4  *)
| Room_remove_user of int * int
| Shared_file_info of shared_info
| Shared_file_upload of int * (* upload *) int64 * (* requests *) int
| Shared_file_unshared of int

(* New message for protocol 5 *)
| Add_section_option of string * Options.option_info * int (* see option_availability *)
  
(* New message for protocol 6 *)
| Add_plugin_option of string * Options.option_info * int

| BadPassword of int (* seconds until logins are possible again, or 0 *)
| CleanTables of (* clients *) int list * (* servers *) int list
| Uploaders of int list
| Pending of int list
| Search of string search_request
| Version of string
  
| GiftServerAttach of string * string
| GiftServerStats of (string * string * string * string) list
| Stats of int * (string * int * network_stat_info list) list  

(* New message for protocol 43 *)
| Request_refused of refusal

(* New messages for protocol 44 *)
| Accounts of accounts
| Account_answer of account_answer

(* New message for protocol 46. From the GUI, 63 is another one *)
| Restart_pending of (string * string * string) list (* name, value in use, new one *)
| System of system_state
| Disks of disk list
| Trackers of int * tracker list option (* None: it is not a torrent *)
| Torrent_file of int * int * torrent_file (* as in GetTorrentFile *)
  
  
let string_of_from_gui t = 
  match t with
  | GuiProtocol _ -> "GuiProtocol"
  | ConnectMore_query -> "ConnectMore_query"
  | CleanOldServers -> "CleanOldServers"
  | KillServer -> "KillServer"
  | ExtendedSearch _ -> "ExtendedSearch"
  | Password _ -> "Password"
  | Search_query _ -> "Search_query"
  | Download_query _ -> "Download_query"
  | Url _ -> "Url"
  | RemoveServer_query _ -> "RemoveServer_query"
  | SaveOptions_query _ -> "SaveOptions_query"
  | RemoveDownload_query _ -> "RemoveDownload_query"
  | ServerUsers_query _ -> "ServerUsers_query"
  | SaveFile _ -> "SaveFile"
  | AddClientFriend _ -> "AddClientFriend"
  | AddUserFriend _ -> "AddUserFriend"
  | RemoveFriend _ -> "RemoveFriend"
  | RemoveAllFriends -> "RemoveAllFriends"
  | FindFriend _ -> "FindFriend"
  | ViewUsers _ -> "ViewUsers"
  | ConnectAll _ -> "ConnectAll"
  | ConnectServer _ -> "ConnectServer"
  | DisconnectServer _ -> "DisconnectServer"
  | SwitchDownload _ -> "SwitchDownload"
  | VerifyAllChunks _ -> "VerifyAllChunks"
  | QueryFormat _ -> "QueryFormat"
  | ModifyMp3Tags _ -> "ModifyMp"
  | CloseSearch _ -> "CloseSearch"
  | SetOption _ -> "SetOption"
  | Command _ -> "Command"
  | Preview _ -> "Preview"
  | ConnectFriend _ -> "ConnectFriend"
  | GetServer_users _ -> "GetServer_users"
  | GetClient_files _ -> "GetClient_files"
  | GetFile_locations _ -> "GetFile_locations"
  | GetServer_info _ -> "GetServer_info"
  | GetClient_info _ -> "GetClient_info"
  | GetFile_info _ -> "GetFile_info"
  | GetUser_info n -> Printf.sprintf "GetUser_info %d" n
  | SendMessage _ -> "SendMessage"
  | EnableNetwork _ -> "EnableNetwork"
  | BrowseUser _ -> "BrowseUser"      

  | MessageToClient _ -> "MessageToClient"
  | GuiExtensions _ -> "GuiExtensions"
  | GetConnectedServers -> "GetConnectedServers"
  | GetDownloadFiles -> "GetDownloadFiles"
  | GetDownloadedFiles -> "GetDownloadedFiles"
  | SetRoomState _ -> "CloseRoom"
      
  | RefreshUploadStats -> "RefreshUploadStats"
  | SetFilePriority _ -> "SetFilePriority"      
  | AddServer_query _ -> "AddServer_query"
      
  | MessageVersions _ -> "MessageVersions"

  | RenameFile _ -> "RenameFile"
  | GetUploaders -> "GetUploaders"
  | GetPending -> "GetPending"
  | GetSearches -> "GetSearches"
  | GetSearch _ -> "GetSearch"

  | ConnectClient _ -> "ConnectClient"
  | DisconnectClient _ -> "DisconnectClient"
  | NetworkMessage _ -> "NetworkMessage"
      
  | GiftAttach _ -> "GiftAttach"
  | GiftStats -> "GiftStats"
  
  | InterestedInSources _ -> "InterestedInSources"
  | GetVersion -> "GetVersion"

  | ServerRename _ -> "ServerRename"
  | ServerSetPreferred _ -> "ServerSetPreferred"
  | GetStats _ -> "GetStats"

  | GetAccounts -> "GetAccounts"
  | Account_request _ -> "Account_request"
  | GetSystem -> "GetSystem"
  | GetDisks -> "GetDisks"
  | GetTrackers _ -> "GetTrackers"
  | GetTorrentFile _ -> "GetTorrentFile"

let string_of_to_gui t =
  match t with
  
  | CoreProtocol _ -> "CoreProtocol"
  
  | Options_info _ -> "Options_info"
  | DefineSearches _ -> "DefineSearches"
  
  | Result_info _ -> "Result_info"
  
  | Search_result _ -> "Search_result"
  | Search_waiting _ -> "Search_waiting"
  
  | File_info _ -> "File_info"
  | File_downloaded _ -> "File_downloaded"
  | File_add_source _ -> "File_add_source"
  | File_update_availability _ -> "File_update_availability"
  | File_remove_source _ -> "File_remove_source"
  
  | Server_busy _ -> "Server_busy"
  | Server_user _ -> "Server_user"
  | Server_state _ -> "Server_state"
  | Server_info _ -> "Server_info"
  
  | Client_info _ -> "Client_info"
  | Client_state _ -> "Client_state"
  | Client_friend _ -> "Client_friend"
  | Client_file _ -> "Client_file"
  
  | Console _ -> "Console"
  
  | Network_info _ -> "Network_info"
  | User_info _ -> "User_info"
  
  | Room_info r -> Printf.sprintf "Room_info %d" r.room_num
  | Room_message _ -> "Room_message"
  | Room_add_user _ -> "Room_add_user"
  
  | Client_stats _ -> "Client_stats"

(* New messages from protocol 3 *)
  | ConnectedServers _ -> "ConnectedServers"
  | DownloadFiles _ -> "DownloadFiles"
  | DownloadedFiles _ -> "DownloadedFiles"
  | MessageFromClient _ -> "MessageFromClient"

(* New message for protocol 4  *)
  | Room_remove_user _ -> "Room_remove_user"
  | Shared_file_info _ -> "Shared_file_info"
  | Shared_file_upload _ -> "Shared_file_upload"
  | Shared_file_unshared _ -> "Shared_file_unshared"

(* New message for protocol 5 *)
  | Add_section_option _ -> "Add_section_option"

(* New message for protocol 6 *)
  | Add_plugin_option _ -> "Add_plugin_option"
  
  | BadPassword _ -> "BadPassword"
      
  | CleanTables _ -> "CleanTables"
  | Uploaders _ -> "Uploaders"
  | Pending _ -> "Pending"
  | Search _ -> "Search"
  | Version _ -> "Version"
      
  | GiftServerAttach _ -> "GiftServerAttach"
  | GiftServerStats _ -> "GiftServerStats"
  | Stats _ -> "Stats"
  | Request_refused _ -> "Request_refused"
  | Accounts _ -> "Accounts"
  | Account_answer _ -> "Account_answer"
  | Restart_pending _ -> "Restart_pending"
  | System _ -> "System"
  | Disks _ -> "Disks"
  | Trackers _ -> "Trackers"
  | Torrent_file _ -> "Torrent_file"
      
type gui_record = {
    mutable gui_num : int;
    mutable gui_search_nums : int list;
    mutable gui_searches : (int * search) list;
    mutable gui_sock : TcpBufferedSocket.t option;
    mutable gui_proto_to_gui_version : int array;
    mutable gui_proto_from_gui_version : int array;
    mutable gui_auth : bool;
    mutable gui_session : int; (* CommonUserDb.user_session at the login *)
    mutable gui_poll : bool;

    mutable gui_send : (gui_record -> to_gui -> unit);
    mutable gui_result_handler : (int -> result -> unit);

    mutable gui_id_counter : int;
    mutable gui_initialized : bool;
    mutable gui_request : int; (* opcode of the last message received *)
    (* the last ones sent, without the numbers of downloads; None if it didn't ask *)
    mutable gui_accounts : accounts option;
    (* the last list of message 63, if it is sent to this GUI *)
    mutable gui_restart : (string * string * string) list option;
    mutable gui_identifiers : (int * int, int) Hashtbl.t;
    mutable gui_identifiers_rev : (int, int * int) Hashtbl.t;
    
    gui_events : gui_events;
    gui_conn : ui_conn;
  }
