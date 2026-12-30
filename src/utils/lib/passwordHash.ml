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

(* Hashes of passwords: "pbkdf2-sha256$<iterations>$<salt>$<hash>", the salt and
   the hash in hexadecimal *)

external pbkdf2_sha256 : string -> string -> int -> string = "ml_pbkdf2_sha256"

let scheme = "pbkdf2-sha256"

(* The core does nothing else meanwhile: about 50 ms on a PC. An old hash keeps
   its own number, so this one can grow *)
let default_iterations = 100_000

(* a file with a huge number would stop the core *)
let max_iterations = 10_000_000

let to_hex s =
  String.concat "" (List.map (fun c -> Printf.sprintf "%02x" (Char.code c))
    (Array.to_list (Array.init (String.length s) (String.get s))))

let of_hex s =
  if String.length s mod 2 <> 0 then failwith "of_hex";
  String.init (String.length s / 2) (fun i ->
    Char.chr (int_of_string ("0x" ^ String.sub s (2 * i) 2)))

(* From the system. Where it has no /dev/urandom, from the generator of OCaml,
   the time and the process *)
let random_bytes n =
  try
    let ic = open_in_bin "/dev/urandom" in
    try
      let s = really_input_string ic n in
      close_in ic;
      s
    with e -> close_in_noerr ic; raise e
  with _ ->
    let prng = Random.State.make_self_init () in
    let seed = Printf.sprintf "%f %d %f" (Unix.gettimeofday ()) (Unix.getpid ()) (Sys.time ()) in
    let b = Buffer.create n in
    while Buffer.length b < n do
      Buffer.add_string b (Digest.string (Printf.sprintf "%s %d %d %d" seed
        (Buffer.length b) (Random.State.bits prng) (Random.State.bits prng)))
    done;
    Buffer.sub b 0 n

let create ?(iterations = default_iterations) password =
  let salt = random_bytes 16 in
  Printf.sprintf "%s$%d$%s$%s" scheme iterations (to_hex salt)
    (to_hex (pbkdf2_sha256 password salt iterations))

(* iterations, salt, hash *)
let parse s =
  match String2.split s '$' with
  | [s; iterations; salt; hash] when s = scheme ->
      let iterations = int_of_string iterations in
      let hash = of_hex hash in
      if iterations < 1 || iterations > max_iterations || String.length hash <> 32 then
        failwith "PasswordHash.parse";
      iterations, of_hex salt, hash
  | _ -> failwith "PasswordHash.parse"

let is_valid s =
  try ignore (parse s); true with _ -> false

(* the time doesn't say where the first difference is *)
let equal a b =
  String.length a = String.length b &&
  (let diff = ref 0 in
    String.iteri (fun i c -> diff := !diff lor (Char.code c lxor Char.code b.[i])) a;
    !diff = 0)

let check password s =
  try
    let iterations, salt, hash = parse s in
    equal (pbkdf2_sha256 password salt iterations) hash
  with _ -> false
