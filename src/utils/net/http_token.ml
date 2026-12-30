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


(* A page of another site can make the browser of the user send requests to the
   web interface, with its login (CSRF). It can't know the token that our own
   pages have in their links and forms.

   The token is added here to the finished pages, and not where each link is
   written, so that the html themes and the pages saved by the users have it
   too. It is only added to links that begin with one of our pages: the address
   of another site must never get it, even with our links inside. *)

let parameter = "token"

(* the ones that do something with their arguments *)
let our_pages = ["submit"; "files"; "results"; "filter"; "wap.wml"]

let has_prefix s pos prefix =
  let len = String.length prefix in
  pos + len <= String.length s &&
  (let rec iter i =
      i = len || (Char.lowercase s.[pos + i] = prefix.[i] && iter (i + 1)) in
    iter 0)

(* the end of the name of one of our pages that begins at [pos] *)
let end_of_page s pos =
  let pos = if pos < String.length s && s.[pos] = '/' then pos + 1 else pos in
  let rec iter = function
    | [] -> None
    | page :: tail ->
        if has_prefix s pos page then Some (pos + String.length page) else iter tail in
  iter our_pages

let index_from s pos c =
  if pos >= String.length s then None
  else try Some (String.index_from s pos c) with Not_found -> None

let is_space c = c = ' ' || c = '\t' || c = '\n' || c = '\r'

(* works in HTML and inside of the strings of a script: it has no quotes *)
let form_field token =
  Printf.sprintf "<input type=hidden name=%s value=%s>" parameter token

let link_argument ?(amp = "&") token = Printf.sprintf "?%s=%s%s" parameter token amp

let form_tag = "<form"
let action_regexp = Str.regexp_case_fold
    "action[ ]*=[ ]*\\\\?[\"']?/?\\([a-z.]+\\)\\\\?[\"' >]"

(* the strings of a script that begin with one of our pages, and the forms that
   it writes *)
let add_to_script token s =
  let len = String.length s in
  let b = Buffer.create (len + 200) in
  let rec iter i =
    if i < len then
      match s.[i] with
      | '\'' | '"' as c ->
          Buffer.add_char b c;
          (match end_of_page s (i + 1) with
            | Some e when e < len && s.[e] = '?' ->
                Buffer.add_substring b s (i + 1) (e - i - 1);
                Buffer.add_string b (link_argument token);
                iter (e + 1)
            | _ -> iter (i + 1))
      | '<' when has_prefix s i form_tag ->
          (match index_from s i '>' with
            | None -> Buffer.add_substring b s i (len - i)
            | Some e ->
                let tag = String.sub s i (e - i + 1) in
                Buffer.add_string b tag;
                (try
                    ignore (Str.search_forward action_regexp tag 0);
                    if List.mem (String.lowercase (Str.matched_group 1 tag)) our_pages then
                      Buffer.add_string b (form_field token)
                  with Not_found -> ());
                iter (e + 1))
      | c -> Buffer.add_char b c; iter (i + 1) in
  iter 0;
  Buffer.contents b

let is_script_attribute name value =
  has_prefix name 0 "on" ||
  (let rec skip i = if i < String.length value && is_space value.[i] then skip (i + 1) else i in
    has_prefix value (skip 0) "javascript:")

let add_to_html token s =
  let len = String.length s in
  let b = Buffer.create (len + len / 8 + 200) in
  let copy first last = Buffer.add_substring b s first (last - first) in
  let is_name_end c = is_space c || c = '=' || c = '>' || c = '/' in
  let rec skip f i = if i < len && f s.[i] then skip f (i + 1) else i in
  let rec text i =
    match index_from s i '<' with
    | None -> copy i len
    | Some tag ->
        copy i tag;
        if has_prefix s tag "<!--" then
          let rec comment i =
            match index_from s i '>' with
            | None -> copy tag len
            | Some e when e >= tag + 6 && s.[e - 1] = '-' && s.[e - 2] = '-' ->
                copy tag (e + 1); text (e + 1)
            | Some e -> comment (e + 1) in
          comment tag
        else
        let name_end = skip (fun c -> not (is_name_end c)) (tag + 1) in
        copy tag name_end;
        let name = String.lowercase (String.sub s (tag + 1) (name_end - tag - 1)) in
        attributes name false name_end
(* [our_form]: a form that is sent to one of our pages *)
  and attributes tag our_form i =
    let next = skip (fun c -> is_space c || c = '/') i in
    copy i next;
    if next < len then
      if s.[next] = '>' then begin
          Buffer.add_char b '>';
          if our_form then Buffer.add_string b (form_field token);
          if tag = "script" then script (next + 1) (next + 1) else text (next + 1)
        end
      else
      (* a first '=' is part of the name: it always goes forward *)
      let name_end = skip (fun c -> not (is_name_end c)) (next + 1) in
      let name = String.lowercase (String.sub s next (name_end - next)) in
      let equal = skip is_space name_end in
      if equal < len && s.[equal] = '=' then begin
          let first = skip is_space (equal + 1) in
          copy next first;
          if first < len && (s.[first] = '"' || s.[first] = '\'') then
            match index_from s (first + 1) s.[first] with
            | None -> copy first len
            | Some last ->
                Buffer.add_char b s.[first];
                let our_form = value tag our_form name (first + 1) last in
                Buffer.add_char b s.[last];
                attributes tag our_form (last + 1)
          else
            let last = skip (fun c -> not (is_space c || c = '>')) first in
            let our_form = value tag our_form name first last in
            attributes tag our_form last
        end
      else begin
          copy next name_end;
          attributes tag our_form name_end
        end
  and value tag our_form name first last =
    let v = String.sub s first (last - first) in
    match end_of_page v 0 with
    | Some e when e < String.length v && v.[e] = '?' ->
        Buffer.add_string b (String.sub v 0 e);
        Buffer.add_string b (link_argument ~amp:"&amp;" token);
        Buffer.add_string b (String.sub v (e + 1) (String.length v - e - 1));
        our_form
    | Some e when e = String.length v && tag = "form" && name = "action" ->
        Buffer.add_string b v;
        true
    | _ ->
        Buffer.add_string b
          (if is_script_attribute name v then add_to_script token v else v);
        our_form
(* until its end tag *)
  and script first i =
    match index_from s i '<' with
    | None -> Buffer.add_string b (add_to_script token (String.sub s first (len - first)))
    | Some e when has_prefix s e "</script" ->
        Buffer.add_string b (add_to_script token (String.sub s first (e - first)));
        text e
    | Some e -> script first (e + 1) in
  text 0;
  Buffer.contents b

(* the token of a request, and its other arguments *)
let take args =
  let ours, others = List.partition (fun (name, _) -> name = parameter) args in
  (match ours with (_, token) :: _ -> Some token | [] -> None), others
