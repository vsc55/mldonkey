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

let hexa_digit x =
  if x >= 10 then Char.chr (Char.code 'A' + x - 10)
  else Char.chr (Char.code '0' + x)

let rec octal x =
  if x < 8 then x else (x mod 10) + 8 * (octal (x / 10))

let int_of_octal_string s =
  let l = String.length s in
  let octal_of_char c =
    int_of_char c - int_of_char '0' in
  let rec octal_aux acc i =
    if i < l then octal_aux (acc * 8 + (octal_of_char s.[i])) (i+1)
    else acc in
  octal_aux 0 0

(* taken from http://kazaan.no-ip.com/~kazaan/item-1094206424.html *)
let dec2bin num len =
  let rec d2b v fig =
    if fig < 0 then ""
    else
      match (v asr fig) land 1 with
          0 -> "0" ^ (d2b v (fig - 1))
        | x -> "1" ^ (d2b v (fig - 1))
  in
    d2b num (len-1)

(* taken from http://www.hh.iij4u.or.jp/~kazaan/old/ObjectiveCaml.html *)
let bin2dec num =
  let s = string_of_int num in
    int_of_string ("0b" ^ s)

let percentage_of_ints v percent =
  int_of_float (
  (float_of_int v *. float_of_int percent /. 100.0) +. 0.5)

(** Extract one entry of a zip file to a new temporary file and return its
    name; the caller has to remove it. The names in the archive are never used
    as file names: archives come from the network. *)
let zip_extract_entry ?(max_size = Misc2.max_extracted_size) ifile e =
  let size = e.Zip.uncompressed_size in
  if e.Zip.is_directory || size < 0 || size > max_size then
    failwith (Printf.sprintf "zip entry %S is a directory or too large" e.Zip.filename);
  let file_out = Filename2.temp_file "arch_" ".tmp" in
  try
    Unix2.tryopen_write_bin file_out (Zip.copy_entry_to_channel ifile e);
    file_out
  with e ->
    (try Sys.remove file_out with _ -> ());
    raise e

let rec zip_add_entry oc file =
  let module U = Unix.LargeFile in
  let s = U.stat file in
  match s.U.st_kind with
    Unix.S_REG ->
      Zip.copy_file_to_entry file oc ~mtime:s.U.st_mtime file
  | Unix.S_DIR ->
      Zip.add_entry "" oc ~mtime:s.U.st_mtime
        (if Filename.check_suffix file "/" then file else file ^ "/");
      Unix2.tryopen_dir file (fun d ->
        try
          while true do
            let e = Unix.readdir d in
            if e <> "." && e <> ".." then 
              zip_add_entry oc (Filename.concat file e)
          done
        with End_of_file -> ())
  | _ -> ()  

let zip_create zipfile files =
  Unix2.tryopen_write_zip zipfile (fun oc ->
    Array.iter (zip_add_entry oc) files)

let gz_extract ?(max_size = Misc2.max_extracted_size) filename =
  let file = ref "" in
  try
    let buffer = Bytes.create 4096 in
    let file_out = Filename2.temp_file "arch_" ".tmp" in
    file := file_out;
    Unix2.tryopen_read_gzip filename (fun ic ->
      Unix2.tryopen_write_bin file_out (fun oc ->
        let rec decompress size =
          let n = Gzip.input ic buffer 0 (Bytes.length buffer) in
          if n = 0 then ()
          else
            begin
              if size + n > max_size then failwith "extracted file too large";
              output oc buffer 0 n;
              decompress (size + n)
            end
        in decompress 0));
    file_out
  with e -> 
    (try if !file <> "" then Sys.remove !file with _ -> ()); 
    raise e

let archive_extract filename archive_type =
  match archive_type with
    "bz2" -> Misc2.bz2_extract filename
  | "gz" -> gz_extract filename
  | _ -> failwith (Printf.sprintf "wrong archive type %s" archive_type)
