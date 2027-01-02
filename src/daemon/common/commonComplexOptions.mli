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

(* While an entry of files.ini, servers.ini or friends.ini is loaded: it is not, but it stays in the file *)
exception Missing_network

(* an element of a list, or what was read when this core can't load it *)
type 'a entry = Loaded of 'a | Kept of Options.option_value

val load : unit -> unit
val save : unit -> unit
val save_files_ini : unit -> bool
val save_downloads : unit -> unit
val save_progress : unit -> unit
val save_sources : unit -> unit
val backup_options : unit -> unit
val allow_saving_ini_files : bool ref
  
val done_files :  CommonTypes.file list Options.option_record
val files :  CommonTypes.file list Options.option_record
val kept_swarmers : unit -> string list

val servers : CommonTypes.server Intmap.t Options.option_record
val friends : CommonTypes.client list Options.option_record
val contacts : CommonTypes.client list ref
  
val customized_queries : unit ->
  (string * CommonTypes.query_entry) list 
val special_queries : (string * string) list Options.option_record
  
val sharing_strategies : (string * CommonTypes.sharing_strategy) list Options.option_record
val sharing_strategy : string -> CommonTypes.sharing_strategy

val shared_directories : 
  CommonTypes.shared_directory list Options.option_record
  
val incoming_dir : bool -> ?user:CommonTypes.userdb -> ?needed_space:int64 -> ?network:string -> ?log:bool -> unit -> CommonTypes.shared_directory
val search_incoming_files : unit -> CommonTypes.shared_directory list
val search_incoming_directories : unit -> CommonTypes.shared_directory list
val shared_directories_including_user_commit : unit -> CommonTypes.shared_directory list

val sharing_only_directory : CommonTypes.sharing_strategy

val swarmers_section : Options.options_section

(* save this file with this function some seconds after it changes *)
val save_when_changed : Options.options_file -> (Options.options_file -> unit) -> unit
val save_changes : unit -> unit
val save_sources_of_downloads : unit -> unit
