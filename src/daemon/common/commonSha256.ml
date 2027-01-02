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

(* The SHA-256 of the shared files, to compare them with the one that a web site
   publishes: the networks don't use it. Each file is read once, and its hash is
   saved for all the networks. *)

open Int64ops
open Printf2
open Options
open CommonOptions

let lprintf_nl fmt =
  lprintf_nl2 "[c256]" fmt

type entry = {
    size : int64;
    mtime : int64; (* milliseconds *)
    hash : string; (* hexadecimal digits in lower case *)
  }

let sha256_ini = create_options_file "shared_sha256.ini"

let saved = define_option (file_section sha256_ini [] "") ["shared_sha256"]
    "The SHA-256 of the shared files: name, size, date in milliseconds, and hash"
    (list_option (tuple4_option (filename_option, int64_option, int64_option, string_option)))
    []

let hashes : (string, entry) Hashtbl.t = Hashtbl.create 127

(* the files that should have a hash, if the option is on *)
let wanted : (string, unit) Hashtbl.t = Hashtbl.create 127

let queue : string Queue.t = Queue.create ()
let queued : (string, unit) Hashtbl.t = Hashtbl.create 127
let computing = ref false

(* when a hash is ready: see CommonShared *)
let ready = ref (fun (_ : string) -> ())

let is_hash s =
  String.length s = 64 &&
  (let ok = ref true in
    String.iter (function
      | '0' .. '9' | 'a' .. 'f' -> ()
      | _ -> ok := false) s;
    !ok)

let _ =
  set_after_load_hook sha256_ini (fun _ ->
      List.iter (fun (name, size, mtime, hash) ->
          if is_hash hash then Hashtbl.replace hashes name { size; mtime; hash }) !!saved;
      saved =:= []);
  set_before_save_hook sha256_ini (fun _ ->
      saved =:= Hashtbl.fold (fun name e l -> (name, e.size, e.mtime, e.hash) :: l) hashes []);
  set_after_save_hook sha256_ini (fun _ -> saved =:= [])

let load () = try Options.load sha256_ini with _ -> ()
let save () = Options.save sha256_ini

let size_and_mtime name =
  let st = Unix.LargeFile.stat name in
  st.Unix.LargeFile.st_size, Int64.of_float (st.Unix.LargeFile.st_mtime *. 1000.)

let find name =
  match Hashtbl.find hashes name with
  | exception Not_found -> None
  | e -> Some e.hash

let part_size = 16L ** 1048576L

let rec next_file () =
  if not !computing && !!share_compute_sha256 then
    match Queue.take queue with
    | exception Queue.Empty -> ()
    | name ->
        Hashtbl.remove queued name;
        if Hashtbl.mem wanted name && not (Hashtbl.mem hashes name) then begin
          match size_and_mtime name with
          | exception _ -> ()
          | size, mtime ->
              computing := true;
              next_part name size mtime (CommonHasher.sha256_init ())
        end;
        next_file ()

and next_part name size mtime state =
  let left = size -- CommonHasher.sha256_length state in
  let finished () =
    computing := false;
    next_file () in
  if not (!!share_compute_sha256 && Hashtbl.mem wanted name) then finished ()
  else if left > 0L then
    CommonHasher.compute_sha256_part name state (min left part_size) (function
      | Some state -> next_part name size mtime state
      | None ->
          (* the next look at the directories tries it again *)
          lprintf_nl "cannot compute the SHA-256 of %s: it can't be read, or it has changed" name;
          finished ())
  else begin
    (match size_and_mtime name with
      | exception _ -> ()
      | now when now <> (size, mtime) ->
          if !verbose_share then lprintf_nl "%s has changed while it was read" name
      | _ ->
          let hash = PasswordHash.to_hex (CommonHasher.sha256_end state) in
          if !verbose_share then lprintf_nl "SHA-256 of %s: %s" name hash;
          Hashtbl.replace hashes name { size; mtime; hash };
          Options.set_changed sha256_ini;
          !ready name);
    finished ()
  end

let add_to_queue name =
  if !!share_compute_sha256 && not (Hashtbl.mem hashes name)
      && not (Hashtbl.mem queued name) then begin
    Hashtbl.add queued name ();
    Queue.add name queue;
    next_file ()
  end

let want name =
  Hashtbl.replace wanted name ();
  add_to_queue name

(* It is not shared anymore. If the file is there, the hash is kept: it can be
   shared again *)
let forget name =
  Hashtbl.remove wanted name;
  if Hashtbl.mem hashes name && not (Sys.file_exists name) then begin
    Hashtbl.remove hashes name;
    Options.set_changed sha256_ini
  end

(* A look at the directories has found this file: its hash may be of other
   contents *)
let check name =
  (match Hashtbl.find hashes name with
    | exception Not_found -> ()
    | e ->
        match size_and_mtime name with
        | exception _ -> ()
        | size, mtime when size = e.size && mtime = e.mtime -> ()
        | _ ->
            Hashtbl.remove hashes name;
            Options.set_changed sha256_ini);
  if Hashtbl.mem wanted name then add_to_queue name

let _ =
  option_hook share_compute_sha256 (fun _ ->
      if !!share_compute_sha256 then
        Hashtbl.iter (fun name () -> add_to_queue name) wanted);
  Heap.add_memstat "CommonSha256" (fun _ buf ->
      Printf.bprintf buf "  hashes: %d\n  waiting: %d\n" (Hashtbl.length hashes)
        (Queue.length queue))
