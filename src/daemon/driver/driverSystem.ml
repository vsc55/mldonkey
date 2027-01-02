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

(* What the core and its computer are using, for the interfaces: version 46 in
   guiProto.ml. In Linux it comes from /proc. In the other systems, and if something
   is missing there, it is -1. *)

open Int64ops
open Printf2
open Options
open CommonOptions
open CommonComplexOptions
open CommonTypes
open GuiProto

let lprintf_nl fmt =
  lprintf_nl2 "[dSy]" fmt

(* milliseconds that never go back *)
external clock : unit -> int64 = "ml_system_clock"
(* of the times in /proc, for each second *)
external ticks : unit -> int = "ml_system_ticks"

(* [f line] for each line, until it raises Exit. Nothing if the file is not there *)
let iter_lines file f =
  try
    let ic = open_in file in
    (try while true do f (input_line ic) done with _ -> ());
    close_in ic
  with _ -> ()

let first_line file =
  let line = ref "" in
  iter_lines file (fun s -> line := s; raise Exit);
  String2.tokens !line

(* processors, and what all of them have worked. "cpu" has the sum: user, nice,
   system, idle, waiting for the disks, interrupts (two) and steal. What comes after
   is already in user *)
let processors () =
  let count = ref 0 and used = ref (-1L) in
  iter_lines "/proc/stat" (fun line ->
      match String2.tokens line with
      | "cpu" :: times ->
          let sum = ref 0L in
          List.iteri (fun i n ->
              if i < 8 && i <> 3 && i <> 4 then sum := !sum ++ Int64.of_string n) times;
          used := !sum ** 1000L // Int64.of_int (ticks ())
      | name :: _ when String2.starts_with name "cpu" -> incr count
      | _ -> raise Exit);
  (if !count = 0 then -1 else !count), !used

(* the sizes of a file with lines as "Name:   1234 kB" *)
let sizes file =
  let list = ref [] in
  iter_lines file (fun line ->
      match String2.tokens (String.map (fun c -> if c = '\t' then ' ' else c) line) with
      | [name; n; "kB"] -> list := (name, Int64.of_string n ** 1024L) :: !list
      | _ -> ());
  fun name -> try List.assoc name !list with Not_found -> -1L

let by_100 s =
  try int_of_float (float_of_string s *. 100. +. 0.5) with _ -> -1

let state () =
  let processors, host_cpu = processors () in
  let memory = sizes "/proc/meminfo" in
  let available =
    match memory "MemAvailable:", memory "MemFree:" with
    | -1L, -1L -> -1L
    | -1L, free -> (* before Linux 3.14 *)
        free ++ max 0L (memory "Buffers:") ++ max 0L (memory "Cached:")
    | available, _ -> available in
  let times = Unix.times () in
  {
    st_uptime = BasicSocket.last_time () - BasicSocket.start_time;
    st_host_uptime = (match first_line "/proc/uptime" with
      | s :: _ -> (try int_of_float (float_of_string s) with _ -> -1)
      | [] -> -1);
    st_system = Unix32.uname ();
    st_processors = processors;
    st_clock = clock ();
    st_cpu = Int64.of_float ((times.Unix.tms_utime +. times.Unix.tms_stime) *. 1000.);
    st_host_cpu = host_cpu;
    st_load = (match first_line "/proc/loadavg" with
      | a :: b :: c :: _ -> by_100 a, by_100 b, by_100 c
      | _ -> -1, -1, -1);
    st_memory = sizes "/proc/self/status" "VmRSS:";
    st_host_memory = memory "MemTotal:";
    st_host_available = available;
    st_connections = BasicSocket.nb_sockets ();
    st_max_connections = !!max_opened_connections;
  }

(***************  The disks ***************)

(* A network disk that does not answer stops who asks for it: each directory is
   asked in its own thread. The number of the question, or -1 *)
external ask : string -> int = "ml_disk_ask"
(* "" if there is no answer yet. Otherwise the disk, and its total and free bytes,
   and the question is forgotten *)
external answer : int -> string = "ml_disk_answer"

let max_wait = 10.

(* the ones without an answer, also of older requests: they are not asked again *)
let asked = ref ([] : (string * int) list)

(* who waits, and until when *)
let waiting = ref []
let answers = ref []
let limit = ref 0.

let directories () =
  let absolute dir =
    Filename2.normalize (if Filename.is_relative dir then Filename.concat (Sys.getcwd ()) dir else dir) in
  (absolute !!temp_directory, 0)
  :: List.map (fun d -> absolute d.shdir_dirname, 1)
    (List.filter (fun d -> d.shdir_strategy = "incoming_files"
        || d.shdir_strategy = "incoming_directories") !!shared_directories)
  @ [Sys.getcwd (), 2]
  @ (if !!log_file = "" then [] else [absolute (Filename.dirname !!log_file), 3])

(* [asked_directories]: the ones of this request, they can change meanwhile *)
let asked_directories = ref []

let check_answers () =
  asked := List.filter (fun (dir, n) ->
      match answer n with
      | "" -> true
      | s ->
          answers := (dir, s) :: !answers;
          false) !asked;
  if !waiting <> [] && (BasicSocket.current_time () > !limit
      || not (List.exists (fun (dir, _) -> List.mem_assoc dir !asked) !asked_directories)) then begin
      let numbers = ref [] and last = ref (-1) in
      let next () = incr last; !last in
      let disks = List.map (fun (dir, use) ->
            let disk, total, free =
              try Scanf.sscanf (List.assoc dir !answers) "%s %Ld %Ld" (fun disk total free ->
                    (try List.assoc disk !numbers with Not_found ->
                        let n = next () in
                        numbers := (disk, n) :: !numbers;
                        n), total, free)
              with _ -> next (), -1L, -1L in
            { dk_directory = dir; dk_use = use; dk_disk = disk; dk_total = total; dk_free = free })
        !asked_directories in
      let handlers = List.rev !waiting in
      waiting := [];
      answers := [];
      List.iter (fun f ->
          try f disks with e ->
              lprintf_nl "exception %s in the answer of the disks" (Printexc2.to_string e)) handlers
    end

(* [f] gets them when all the disks have answered, or after 10 seconds *)
let disks f =
  if !waiting = [] then begin
      asked_directories := directories ();
      answers := [];
      limit := BasicSocket.current_time () +. max_wait;
      List.iter (fun (dir, _) ->
          if not (List.mem_assoc dir !asked) then
            let n = ask dir in
            if n >= 0 then asked := (dir, n) :: !asked) !asked_directories
    end;
  waiting := f :: !waiting

let _ =
  BasicSocket.add_infinite_timer 0.2 (fun _ ->
      if !asked <> [] || !waiting <> [] then check_answers ())
