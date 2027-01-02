(* Copyright 2002 b8_bavard, b8_fee_carabine, INRIA *)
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


(* HTTP Requests:
  GET, POST, HEAD, PUT, DELETE, TRACE, OPTIONS, CONNECT
*)

open Printf2
open BasicSocket
open Url
open TcpBufferedSocket
open Int64ops


type http_request =
  GET
| POST
| HEAD
| PUT
| DELETE
| TRACE

type error = [ `Not_supported of string | `HTTP of int | `RST of BasicSocket.close_reason | `DNS | `Block of Ip.t
  | `Certificate of string | `Cut | `Redirection of string ]

let show_error = function
| `Not_supported reason -> reason
| `HTTP code -> Printf.sprintf "HTTP error code %d" code
| `RST reason -> Printf.sprintf "Connection closed : %s" (BasicSocket.string_of_reason reason)
| `DNS -> Printf.sprintf "DNS resolution failed"
| `Block ip -> Printf.sprintf "Blocked connection to %s" (Ip.to_string ip)
| `Certificate why -> "The certificate of the server is not accepted: " ^ why
| `Cut -> "The connection was cut before the end"
| `Redirection reason -> reason

let verbose = ref false

type request = {
    req_headers : ( string * string ) list;
    req_user_agent : string;
    req_accept : string;
    req_proxy : (string * int * (string * string) option) option; (* (host,port,(login,password)) *)
    mutable req_url : url;
    mutable req_gzip : bool;
    mutable req_save_to_file_time : float;
    req_request : http_request;
    req_referer : Url.url option;
    req_retry : int;
    req_max_retry : int;
    req_retry_unavailable : bool;
    req_save : bool;
    req_max_total_time : float;
    req_filter_ip : (Ip.t -> bool);
    req_max_size : int;
  }

type content_handler = 
  int64 -> (string * string) list -> TcpBufferedSocket.t -> int -> unit

let log_prefix = "[HTTPcl]"

let lprintf_nl fmt =
  lprintf_nl2 log_prefix fmt

let basic_request = {
    req_url = Url.of_string "http://mldonkey.sf.net/";
    req_referer = None;
    req_save_to_file_time = 0.;
    req_request = GET;
    req_gzip = false;
    req_proxy = None;
    req_headers = [];
    req_user_agent = "Wget 1.4";
    req_accept = "*/*";
    req_retry = 0;
    req_max_retry = 0;
    req_retry_unavailable = true;
    req_save = false;
    req_max_total_time = infinite_timeout;
    req_filter_ip = (fun _ -> true);
    req_max_size = 256 * 1024 * 1024;
  }

(* Why an address can't be used, or None. Without TLS an https address with a port
   would get the request without encryption. A proxy receives the complete address
   then, and can use TLS by itself. *)
let not_supported proxy url =
  if not Tls.available && proxy = None && String2.starts_with (String.lowercase url) "https:" then
    Some "https addresses are not supported, only http: this core was built without TLS"
  else None

let check_supported r =
  match not_supported r.req_proxy (Url.to_string r.req_url) with
  | Some reason -> failwith reason
  | None -> ()

(* A URL can come from a torrent, a feed or a redirection, and each part of it
   goes in a line of the request: with an end of line or a space in it, it
   would be another header or another request. *)
let is_unsafe_char c = c <= ' ' || c = '\127'

let escape_path s =
  let res = Buffer.create (String.length s) in
  String.iter (fun c ->
      if is_unsafe_char c then Printf.bprintf res "%%%02X" (Char.code c)
      else Buffer.add_char res c) s;
  Buffer.contents res

let check_host s =
  String.iter (fun c ->
      if is_unsafe_char c then failwith "Invalid character in host name") s;
  s

let clean_header s =
  String.map (fun c -> if c = '\r' || c = '\n' then ' ' else c) s

let is_secret_header name =
  List.mem (String.lowercase name)
    ["authorization"; "proxy-authorization"; "cookie"; "set-cookie"]

let request_for_log s =
  let lines = List.map (fun line ->
      let name, _ = String2.cut_at line ':' in
      if is_secret_header name then name ^ ": (hidden)\r" else line)
    (String2.split s '\n') in
  String.escaped (String.concat "\n" lines)

let is_https url = url.Url.proto = "https"

(* The proxy only connects with the server, and TLS goes through it *)
let uses_tunnel r = Tls.available && r.req_proxy <> None && is_https r.req_url

let host_header url =
  let host = check_host url.Url.server in
  let default = if is_https url then 443 else 80 in
  if url.port <> default then Printf.sprintf "%s:%d" host url.port else host

(* without the page *)
let site_url url = Printf.sprintf "%s://%s/" url.Url.proto (host_header url)

let absolute_url = Str.regexp "[a-zA-Z][a-zA-Z0-9+.-]*://"

(* Where a redirection goes: Location can be only a part of the address, and can't be
   understood if it is the address of nothing *)
let location_url old location =
  let location = fst (String2.cut_at (String.trim location) '#') in
  if location = "" then failwith "It redirects to nowhere";
  let site = Printf.sprintf "%s://%s" old.Url.proto (host_header old) in
  let rec relative dir s =
    if String2.starts_with s "./" then relative dir (String2.after s 2)
    else if String2.starts_with s "../" then
      relative (if dir = "/" then dir else Filename.concat (Filename.dirname (Filename.dirname (dir ^ "x"))) "")
        (String2.after s 3)
    else dir ^ s in
  let text =
    if Str.string_match absolute_url location 0 then begin
        let scheme = Str.match_end () in
        String.lowercase (String.sub location 0 scheme) ^ String2.after location scheme
      end
    else if String2.starts_with location "//" then old.Url.proto ^ ":" ^ location
    else if location.[0] = '/' then site ^ location
    else if location.[0] = '?' then site ^ old.Url.short_file ^ location
    else
      let file = old.Url.short_file in
      let dir = try String.sub file 0 (String.rindex file '/' + 1) with Not_found -> "/" in
      site ^ relative dir location in
  let url = Url.of_string text in
  if url.Url.server = "" then failwith "It redirects to an address that is not right";
  (* the password is only for the same server, and never without the encryption that it had *)
  if url.Url.user = "" && old.Url.user <> ""
    && String.lowercase url.Url.server = String.lowercase old.Url.server
    && (url.Url.proto = old.Url.proto && url.Url.port = old.Url.port
      || (old.Url.proto, old.Url.port, url.Url.proto, url.Url.port) = ("http", 80, "https", 443))
  then Url.with_login url old.Url.user old.Url.passwd
  else url

(* Why a redirection can't be followed *)
let redirection_error proxy url =
  match not_supported proxy (Url.to_string url), url.Url.proto with
  | Some reason, _ -> Some (`Not_supported reason)
  | None, ("http" | "https") -> None
  | None, proto -> Some (`Redirection (Printf.sprintf "It redirects to an address of %s, and only http%s can be used"
      (String.escaped proto) (if Tls.available then " and https" else "")))

let proxy_authorization r =
  match r.req_proxy with
  | Some (_,_,Some (login,password)) ->
      Printf.sprintf "Proxy-Authorization: Basic %s\r\n" (Base64.encode (login ^ ":" ^ password))
  | _ -> ""

let make_connect_request r =
  Printf.sprintf "CONNECT %s:%d HTTP/1.0\r\nHost: %s:%d\r\nUser-Agent: %s\r\n%s\r\n"
    (check_host r.req_url.server) r.req_url.port r.req_url.server r.req_url.port
    r.req_user_agent (proxy_authorization r)

let make_full_request r =
  let url = r.req_url in
  let to_proxy = r.req_proxy <> None && not (uses_tunnel r) in
  let args = url.args in
  let res = Buffer.create 80 in
  let is_real_post = r.req_request = POST && args <> [] in
  if is_real_post
  then Buffer.add_string res "POST "
  else 
    Buffer.add_string res (if r.req_request = HEAD then "HEAD " else "GET ");
  Buffer.add_string res (
    let url = 
      if to_proxy
      then  Url.to_string_no_args url
      else url.short_file
    in
  (* I get a lot more bittorrent urls with this line: *)
  let url = escape_path url in
    let url = if is_real_post then url else
        Url.put_args url args
    in
    url);
  Printf.bprintf res " HTTP/1.0\r\nHost: %s\r\n" (host_header url);
  List.iter (fun (a,b) ->
      Printf.bprintf res "%s: %s\r\n" (clean_header a) (clean_header b)
  ) r.req_headers;
  (* the size that HEAD gives has to be the one of the file, and not of its compressed copy *)
  if r.req_request <> HEAD then Printf.bprintf res "Accept-Encoding: gzip\r\n";
  Printf.bprintf res "User-Agent: %s\r\n" r.req_user_agent;
  Printf.bprintf res "Accept: %s\r\n" r.req_accept;
  Printf.bprintf res "Connection: close\r\n";
  begin match r.req_referer with 
  | None -> ()
  | Some url -> Printf.bprintf res "Referer: %s\r\n" (escape_path (Url.to_string_no_args url))
  end;
  if to_proxy then Buffer.add_string res (proxy_authorization r);
  if url.user <> "" then begin
    let userpass = Printf.sprintf "%s:%s" url.user url.passwd in
    Printf.bprintf res "Authorization: Basic %s\r\n" (Base64.encode userpass)
  end;
  if is_real_post then begin
      let post = Buffer.create 80 in
      let rec make_post = function
          | [] -> assert false
        | [a, b] ->
            Printf.bprintf post "%s%c%s" (Url.encode a) '=' (Url.encode b)
        | (a,b)::l ->
            Printf.bprintf post "%s%c%s%c" 
              (Url.encode a) '=' (Url.encode b) '&';
            make_post l in
      make_post args;
      Printf.bprintf res "Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n%s"
        (Buffer.length post) (Buffer.contents post)
    end else
    Buffer.add_string res "\r\n";
  let s = Buffer.contents res in
  if !verbose then
    lprintf_nl "make_full_request on URL: %s" (request_for_log s);
  s

let split_head s =
  let rec iter pos1 res =
    try
      let pos3 = String.index_from s pos1 '\n' in
      let pos2 = if pos3 > 0 && s.[pos3 - 1] = '\r' then pos3 - 1 else pos3 in
      let line = String.sub s pos1 (pos2 - pos1) in
      if line = "" then List.rev res else
      iter (pos3+1) (line :: res)
    with _ -> 
        let last_line = String.sub s pos1 (String.length s - pos1) in
        List.rev (if last_line = "" then res else last_line :: res)
  in
  iter 0 []

let parse_header headers_handler sock header =
  let headers = split_head header in
  match headers with 
    [] -> failwith "Ill formed reply"
  | ans :: headers ->
      if !verbose then lprintf_nl "parse_header: ANSWER %s" ans;
      let ans_code = int_of_string (String.sub ans 9 3) in
      let headers = List.map (fun s ->
            let sep = String.index s ':' in
            (* TODO: we should lowercase the names here!
               The header-names are case-insensitive,
               therefore we only use lowercased names. *)
            let name_head = String.sub s 0 sep in
            let size = String.length s in
            let content_head = String.sub s (sep+2) (size-sep-2) in
            (name_head, content_head)
        ) headers in
      try
        headers_handler sock ans_code headers;
      with _ -> 
          TcpBufferedSocket.close sock (Closed_for_error "bad header")

let read_header header_handler sock nread =  
  let b = TcpBufferedSocket.buf sock in
  let end_pos = b.pos + b.len in
  let new_pos = end_pos - nread in
  (* the end of the header has up to three characters: "\n\r\n" *)
  let new_pos = max b.pos (new_pos - 2) in
  (*
  lprintf "received [%s]" (String.escaped
      (String.sub b.buf new_pos nread));
  *)
  let rec iter i =
    let end_pos = b.pos + b.len in
    if i < end_pos then
      if Bytes.get b.buf i = '\n' && i <= end_pos - 2 then
        let c = (Bytes.get b.buf (i+1)) in
        if c = '\n' then
          let len = i + 2 - b.pos in
          let header = Bytes.sub_string b.buf b.pos len in
          buf_used b len;
          header_handler sock header
        else
        if c = '\r' && i <= end_pos - 3 && (Bytes.get b.buf (i+2)) = '\n' then
          let len = i + 3 - b.pos in
          let header = Bytes.sub_string b.buf b.pos len in
          buf_used b len;
          header_handler sock header
        else 
          iter (i+1)
      else
        iter (i+1)
    else
      ()
  in
  iter new_pos

let http_reply_handler nr headers_handler sock nread =
(*  lprintf "http_reply_handler\n"; *)
  nr := true;
  read_header (parse_header headers_handler) sock nread
  

let def_ferr = (fun _ -> ())

(* without any data; the connection is included *)
let request_timeout = 120.

let rec get_page r content_handler f ferr =
  check_supported r;
  let ok = ref false in
  (* what is still to come, if the server says it *)
  let missing = ref (-1L) in
  (* another request does the job now: the end of this one is not the result *)
  let replaced = ref false in
  let ferr =
    let err_done = ref false in (* call not more than once *)
    fun c -> if not !err_done then begin err_done := true; ferr c; end 
  in
  let rec get_url level r =
  try
    let url = r.req_url in
    let level = r.req_retry in
    let request = make_full_request r in
    let server, port =
      match r.req_proxy with
      | None -> url.server, url.port
      | Some (s, p, _) -> s, p
    in
(*    lprintf "async_ip ...\n"; *)
    Ip.async_ip server (fun ip ->
        (* the one of the request: the proxy is chosen by the user *)
        let target =
          if r.req_proxy = None then Some ip
          else try Some (Ip.of_string url.server) with _ -> None in
        match target with
        | Some ip when not (r.req_filter_ip ip) -> ferr (`Block ip)
        | _ ->
(*         lprintf "IP done %s:%d\n" (Ip.to_string ip) port;*)
        let token = create_token unlimited_connection_manager in
        let sock = TcpBufferedSocket.connect token "http client connecting"
          (try Ip.to_inet_addr ip with e -> raise Not_found) port
          (fun sock e -> 
(*             if !verbose then lprintf_nl "Event %s" (string_of_event e); *)
            match e with (* FIXME content-length check *)
            | BASIC_EVENT (CLOSED _) when !replaced -> ()
            | BASIC_EVENT (CLOSED Closed_by_peer) when !ok && !missing <> 0L && tls_was_cut sock ->
                ferr `Cut
            | BASIC_EVENT (CLOSED (Closed_by_user | Closed_by_peer)) when !ok -> f ()
            | BASIC_EVENT (CLOSED _) when tls_problems sock <> [] ->
                let why = Tls.string_of_problems (tls_problems sock) in
                lprintf_nl "%s: the certificate is not accepted: %s"
                  (Url.to_string_no_args url) why;
                ferr (`Certificate why)
            | BASIC_EVENT (CLOSED reason) -> ferr (`RST reason)
            | BASIC_EVENT LTIMEOUT -> close sock Closed_for_lifetime
            | BASIC_EVENT RTIMEOUT -> close sock Closed_for_timeout
            | _ -> ())
        in

        let nread = ref false in
        if !verbose then 
          lprintf_nl "get_page: %s" (request_for_log request);
        let send () =
          if is_https url && Tls.available then tls_client sock url.server;
          TcpBufferedSocket.write_string sock request;
          TcpBufferedSocket.set_reader sock (http_reply_handler nread
              (default_headers_handler url level)) in
        (try
          if uses_tunnel r then begin
              TcpBufferedSocket.write_string sock (make_connect_request r);
              TcpBufferedSocket.set_reader sock (read_header
                  (parse_header (fun sock code _ ->
                        if code >= 200 && code < 300 then send ()
                        else begin
                            lprintf_nl "the proxy refuses the connection with %s: %d" url.server code;
                            ferr (`HTTP code);
                            close sock Closed_by_user
                          end)))
            end else send ()
        with e ->
            ferr (`RST (Closed_for_exception e));
            close sock (Closed_for_exception e));
        set_rtimeout sock request_timeout;
        set_lifetime sock r.req_max_total_time;
    )
    (fun () -> ferr `DNS);
  with e -> 
    lprintf_nl "error in get_url"; 
    raise Not_found

  and default_headers_handler old_url level sock ans_code headers =
    let print_headers () =
      List.iter (fun (name, value) ->
          lprintf_nl "[%s]=[%s]" name (if is_secret_header name then "(hidden)" else value);
        ) headers;
    in
    if !verbose then print_headers ();
    match ans_code with
    | 200 ->
        ok := true;
        let content_length = ref (-1L) in
        List.iter (fun (name, content) ->
            match String.lowercase name with
            | "content-length" ->
                (try
                  content_length := Int64.of_string content
                with _ ->
                  lprintf_nl "bad content length [%s]" content)
            | "content-encoding" ->
                if String.lowercase content = "gzip" then r.req_gzip <- true
            | _ -> ()
        ) headers;
        let location = "Location", Url.to_string old_url in
        let content_handler = content_handler !content_length (location::headers) in
        (* the answer to HEAD has the length, but never the data *)
        missing := if r.req_request = HEAD then 0L else !content_length;
        let content_handler sock nread =
          if !missing > 0L then missing := max 0L (!missing -- Int64.of_int nread);
          content_handler sock nread in
        set_reader sock content_handler;
        let buf = TcpBufferedSocket.buf sock in
        if buf.len > 0 then
          content_handler sock buf.len

    | 301 | 302 | 303 | 304 | 307 | 308 ->
        if !verbose then lprintf_nl "%d: Redirect" ans_code;
        let location = try snd (List.find (fun (name, _) ->
            String.lowercase name = "location") headers) with Not_found -> "" in
        let stop error =
          ferr error;
          close sock Closed_by_user in
        begin match (try `Url (location_url old_url location) with
            | Failure reason -> `Error (`Redirection reason)
            | _ -> `Error (`Redirection "It redirects to an address that is not right")) with
        | `Error error ->
            lprintf_nl "%s: %s" (Url.to_string_no_args old_url) (show_error error);
            print_headers ();
            stop error
        | `Url new_url ->
        match redirection_error r.req_proxy new_url with
        | Some error ->
            lprintf_nl "%s redirects to %s: %s" (Url.to_string_no_args old_url)
              (String.escaped (Url.to_string_no_args new_url)) (show_error error);
            stop error
        | None when r.req_retry >= r.req_max_retry ->
            lprintf_nl "%s: more than %d redirections, aborting." (Url.to_string_no_args old_url) r.req_max_retry;
            stop (`Redirection (Printf.sprintf "It redirects more than %d times" r.req_max_retry))
        | None ->
            if !verbose then lprintf_nl "Redirected to %s" (Url.to_string_no_args new_url);
            r.req_url <- new_url;
            (* credentials were meant for the first host only *)
            let same_host =
              String.lowercase new_url.Url.server = String.lowercase old_url.Url.server
              (* nor without the encryption that they had *)
              && (is_https new_url || not (is_https old_url)) in
            let headers =
              if same_host then r.req_headers
              else List.filter (fun (name, _) ->
                  let name = String.lowercase name in
                  name <> "cookie" && name <> "authorization") r.req_headers in
            let r = { r with
              req_url = new_url;
              req_headers = headers;
              (* as the browsers do: another host only knows the site, not the page *)
              req_referer = (match r.req_referer with
                | Some u when not same_host -> Some { u with Url.short_file = "/" }
                | referer -> referer);
              req_retry = r.req_retry + 1
            } in
            get_page r content_handler f ferr;
            replaced := true;
            close sock Closed_by_user
        end

    | 400 when r.req_request = HEAD ->
        lprintf_nl "Error 400 received for HEAD %s, re-try GET" (Url.to_string_no_args r.req_url);
        let r2 = {
          r with
          req_request = GET;
        } in
        get_page r2 content_handler f ferr;
        replaced := true;
        close sock Closed_by_user

    | 404 ->
        lprintf_nl "404: Not found for: %s" (Url.to_string_no_args r.req_url);
        close sock (Closed_for_error "bad reply");
        ferr (`HTTP ans_code);
        raise Not_found

    | 502 | 503 | 504 ->
        if !verbose then lprintf_nl "%d: Unavailable" ans_code;
  let retrynum = r.req_retry in
        if r.req_retry_unavailable && retrynum < r.req_max_retry then begin
          if !verbose then print_headers ();
      let seconds = (retrynum+1)*10 in
              lprintf_nl "retry %d/%d in %d seconds for %s"
          (retrynum+1) r.req_max_retry seconds (Url.to_string_no_args r.req_url);
          let r = { r with 
            req_retry = retrynum+1 
          } in
          add_timer (float(seconds)) (fun t ->
            try get_page r content_handler f ferr
            with e -> ferr (`HTTP ans_code); raise e);
          replaced := true;
          close sock Closed_by_user
    end
        else begin
          lprintf_nl "more than %d retries, aborting." r.req_max_retry;
          ferr (`HTTP ans_code);
          raise Not_found
        end
          
    | _ ->
        lprintf_nl "%d: bad reply for: %s"
          ans_code (Url.to_string_no_args r.req_url);
        close sock (Closed_for_error "bad reply");
        ferr (`HTTP ans_code);
        raise Not_found
  in
  get_url 0 r

(** Copy all data from [input] to [output] *)
let io_copy ?(max_size = max_int) input output =
  try
    let size = 16 * 1024 in
    let s = String.create size in
    let total = ref 0 in
    while true do
      let n = IO.input input s 0 size in
      if n = 0 then raise IO.No_more_input;
      total := !total + n;
      if !total > max_size then failwith "Http_client: content too large";
      ignore (IO.really_output output s 0 n)
    done
  with IO.No_more_input -> ()

let wget ?(ferr=def_ferr) r f =
  check_supported r;

  let file_buf = Buffer.create 1000 in
  let file_size = ref 0L in

  try
  get_page r (fun maxlen headers sock nread ->
(*      lprintf "received %d\n" nread; *)
      let buf = TcpBufferedSocket.buf sock in
      
      if nread > 0 then begin
          let left = 
            if maxlen >= 0L then
              min (Int64.to_int (maxlen -- !file_size)) nread
            else nread
          in
          if Int64.to_int !file_size + left > r.req_max_size then begin
            lprintf_nl "Content too large for url %s" (Url.to_string r.req_url);
            buf_used buf nread;
            TcpBufferedSocket.close sock (Closed_for_error "content too large")
          end else begin
          Buffer.add_bytes file_buf (Bytes.sub buf.buf buf.pos left);
          buf_used buf left;
          file_size := !file_size ++ (Int64.of_int left);
          if nread > left then
            TcpBufferedSocket.close sock Closed_by_user
          end
        end
  )
  (fun _ ->  
      let s = Buffer.contents file_buf in
      if s = "" then begin
          lprintf_nl "Empty content for url %s"
            (Url.to_string r.req_url);
      end;
      
      let webinfos_dir = "web_infos" in
      Unix2.safe_mkdir webinfos_dir;
      Unix2.can_write_to_directory webinfos_dir;
      
      let base = Filename.basename r.req_url.Url.short_file in
      (* Base could be "." for http://site.com/ *)
      let base = if base = "." || base = "/"
        then begin
          let prng = Random.State.make_self_init () in
          let rnd = (Random.State.bits prng) land 0xFFFFFF in
          Printf.sprintf "http_%06x.tmp" rnd 
        end else base 
      in

      let filename = Filename.concat webinfos_dir base in
      if !verbose then lprintf_nl "Filename: %s" filename;
      if r.req_gzip then
      begin
        try
          Unix2.tryopen_write_bin filename begin fun oc ->
            let gz = Gzip.input_io (IO.input_string s) in
            io_copy ~max_size:r.req_max_size gz (IO.output_channel oc)
          end
        with e ->
          lprintf_nl "Exception %s while uncompressing content from %s" (Printexc2.to_string e) (Url.to_string r.req_url);
          Sys.remove filename;
          raise Not_found
      end
      else
        Unix2.tryopen_write_bin filename (fun oc -> output_string oc s);
      if r.req_save_to_file_time <> 0. then
        Unix.utimes filename r.req_save_to_file_time r.req_save_to_file_time;
      try
        (f filename : unit);
        if not r.req_save then Sys.remove filename
      with e ->  
        lprintf_nl "Exception %s in loading downloaded file %s" (Printexc2.to_string e) filename;
        Sys.remove filename;
        raise Not_found
  ) ferr
  with e -> 
    lprintf_nl "Exception %s in wget" (Printexc2.to_string e); 
    raise Not_found

let whead2 r f ferr = 
  get_page r
    (fun maxlen headers ->
      (try f headers with _ -> ());
      fun sock nread -> 
        close sock Closed_by_user
    )
  (fun _ ->  ())
  ferr

let whead r f = whead2 r f def_ferr

let wget_string r f ?(ferr=def_ferr) progress =
    
  let file_buf = Buffer.create 1000 in
  let file_size = ref 0L in

  get_page r
    (fun maxlen headers sock nread ->
        let buf = TcpBufferedSocket.buf sock in
        
        if nread > 0 then begin
            let left = 
              if maxlen >= 0L then
                min (Int64.to_int (maxlen -- !file_size)) nread
              else nread
          in
          if Int64.to_int !file_size + left > r.req_max_size then begin
            lprintf_nl "Content too large for url %s" (Url.to_string r.req_url);
            buf_used buf nread;
            TcpBufferedSocket.close sock (Closed_for_error "content too large")
          end else begin
          Buffer.add_bytes file_buf (Bytes.sub buf.buf buf.pos left);
          progress left maxlen;
          buf_used buf left;
          file_size := !file_size ++ (Int64.of_int left);
          if nread > left then
            TcpBufferedSocket.close sock Closed_by_user
          end
        end)
  (fun _ ->
      let content = 
        if r.req_gzip then
          try
            let io = Gzip.input_io (IO.input_string (Buffer.contents file_buf)) in
            let out = IO.output_string () in
            io_copy ~max_size:r.req_max_size io out;
            IO.close_out out
          with e -> 
            lprintf_nl "Exception %s while uncompressing content from %s" (Printexc2.to_string e) (Url.to_string r.req_url);
            raise Not_found
        else
          Buffer.contents file_buf
      in
      f content
  ) ferr


let split_header header =
  let len = String.length header in
  let header_bytes = Bytes.of_string header in
  for i = 0 to len - 1 do
    if Bytes.get header_bytes i = '\r' then
      Bytes.set header_bytes i '\n'
  done;
  for i = len - 1 downto 1 do
    if Bytes.get header_bytes (i - 1) = '\n' then
      if Bytes.get header_bytes i = ' ' then (
        Bytes.set header_bytes i ',';
        Bytes.set header_bytes (i - 1) ','
      ) else if Bytes.get header_bytes i = ',' then
        Bytes.set header_bytes (i - 1) ','
  done;
  String2.split_simplify (Bytes.unsafe_to_string header_bytes) '\n'

let cut_headers headers =
  try
    List.map (fun s ->
        let pos = String.index s ':' in
        let len = String.length s in
        let key = String.sub s 0 pos in
        String.lowercase key, if pos+1 < len && s.[pos+1] = ' ' then
          String.sub s (pos+2) (len-pos-2), key
        else
          String.sub s (pos+1) (len-pos-1), key
    ) headers
  with e ->
      lprintf_nl "Exception in cut_headers: %s" (Printexc2.to_string e);
      raise e
