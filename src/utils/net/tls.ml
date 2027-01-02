(* See tls.mli. The work is done in tls_c.c *)

type t
type credentials

external available_ : unit -> bool = "ml_tls_available"
external client : string -> t = "ml_tls_client"
external server : credentials -> t = "ml_tls_server"
external credentials : string -> string -> credentials = "ml_tls_credentials"
external self_signed : string list -> int -> string = "ml_tls_self_signed"
external feed : t -> bytes -> int -> int -> unit = "ml_tls_feed"
external eof : t -> unit = "ml_tls_eof"
external handshake_ : t -> int = "ml_tls_handshake"
external read_ : t -> bytes -> int -> int -> int = "ml_tls_read"
external write_ : t -> bytes -> int -> int -> int = "ml_tls_write"
external output : t -> bytes -> int -> int -> int = "ml_tls_output"
external sent : t -> int -> unit = "ml_tls_sent"
external to_send : t -> int = "ml_tls_to_send"
external bye : t -> unit = "ml_tls_bye"
external error : t -> string = "ml_tls_error"
external problems_ : t -> int = "ml_tls_problems"
external free : t -> unit = "ml_tls_free"

let available = available_ ()

type progress = Done | More | Failed

let handshake t =
  match handshake_ t with
  | 1 -> Done
  | 0 -> More
  | _ -> Failed

type read = Read of int | Nothing | End | Read_failed

let read t s pos len =
  match read_ t s pos len with
  | 0 -> Nothing
  | -1 -> End
  | n when n > 0 -> Read n
  | _ -> Read_failed

let write t s pos len = write_ t s pos len >= 0

type problem =
| Unknown_authority
| Self_signed
| Expired
| Not_valid_yet
| Another_name
| Other_problem

(* 32 is for a certificate that is not the saved one: see the plan *)
let numbers = [
    Unknown_authority, 1; Self_signed, 2; Expired, 4; Not_valid_yet, 8;
    Another_name, 16; Other_problem, 64;
  ]

let problems t =
  let n = problems_ t in
  List.map fst (List.filter (fun (_, bit) -> n land bit <> 0) numbers)

let string_of_problem = function
| Unknown_authority -> "it is of an unknown authority"
| Self_signed -> "it is self-signed"
| Expired -> "it has expired"
| Not_valid_yet -> "it is not valid yet"
| Another_name -> "it is for another name"
| Other_problem -> "it is not valid"

let string_of_problems list = String.concat ", " (List.map string_of_problem list)
