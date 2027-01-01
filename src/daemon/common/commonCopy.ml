(* Copy files to another file system while the core continues to work. One copy at a time *)

open Printf2

let lprintf_nl fmt =
  lprintf_nl2 "[cCo]" fmt

(* source and destination of each file, all of them ended by \000 *)
external copy_start : string -> int -> bool = "ml_copy_start"
external copy_done : unit -> bool = "ml_copy_done"
external copy_error : unit -> string = "ml_copy_error"
external copy_cancel : unit -> unit = "ml_copy_cancel"

(* what to do when the current one ends *)
let current = ref (None : (string option -> unit) option)

(* [handler] gets the error, None if all the files are there. After an error some
   of them can be there, also incomplete: they are of the caller, that has to remove
   them. The destinations must not exist *)
let start files handler =
  if !current <> None then failwith "another copy is not finished";
  let names = String.concat "" (List.map (fun (source, destination) ->
      source ^ "\000" ^ destination ^ "\000") files) in
  if not (copy_start names (List.length files)) then failwith "cannot start the copy";
  current := Some handler

(* the handler is called too, when the thread has stopped *)
let cancel () =
  if !current <> None then copy_cancel ()

(* only for the end of the core: the thread closes its files, if the disk answers *)
let cancel_and_wait seconds =
  if !current <> None then begin
    copy_cancel ();
    current := None;
    let limit = Unix.gettimeofday () +. seconds in
    while not (copy_done ()) && Unix.gettimeofday () < limit do
      try ignore (Unix.select [] [] [] 0.02) with Unix.Unix_error (Unix.EINTR, _, _) -> ()
    done
  end

let _ =
  BasicSocket.add_infinite_timer 0.2 (fun _ ->
      match !current with
      | Some handler when copy_done () ->
          current := None;
          let error = match copy_error () with "" -> None | s -> Some s in
          (try handler error with e ->
              lprintf_nl "exception %s at the end of a copy" (Printexc2.to_string e))
      | _ -> ())
