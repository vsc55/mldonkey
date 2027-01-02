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

type http_request =
  GET
| POST
| HEAD
| PUT
| DELETE
| TRACE
  
  (*
| OPTIONS of url option (* None = '*' *)
| CONNECT of string * int
*)
val verbose : bool ref 
  
type request = {
    req_headers : ( string * string ) list;
    req_user_agent : string;
    req_accept : string;
    req_proxy : (string * int * (string * string) option) option; (** (host,port,(login,password)) *)
    mutable req_url : Url.url;
    mutable req_gzip : bool;
    mutable req_save_to_file_time : float;
(* re-download a saved file only if newer *)
    req_request : http_request;
    req_referer : Url.url option;
    req_retry : int;
    (** redirections to follow, and how many times to ask again *)
    req_max_retry : int;
    (** ask again later a server that answers 502, 503 or 504 *)
    req_retry_unavailable : bool;
    req_save : bool;
    (** maximum time whole request processing is allowed to take, in seconds *)
    req_max_total_time : float;
    (** this function is called after DNS resolution,
        returning [false] will block connection to the given ip
        and HTTP request will fail with `Block error *)
    req_filter_ip : (Ip.t -> bool);
    (** maximum size of the content (after gzip decompression), the request
        fails beyond it *)
    req_max_size : int;
  }

type content_handler = 
  int64 -> (string * string) list -> TcpBufferedSocket.t -> int -> unit

val basic_request : request

(** either HTTP error code or low-level network error or DNS, or a redirection
    to an address that is not supported. [`Certificate]: why the one of an https
    server is not accepted. [`Cut]: an https answer without its end.
    [`Redirection]: why a redirection was not followed *)
type error = [ `Not_supported of string | `HTTP of int | `RST of BasicSocket.close_reason | `DNS | `Block of Ip.t
  | `Certificate of string | `Cut | `Redirection of string ]
val show_error : error -> string

(** [not_supported proxy url]: why this address can't be used, or None. The
    requests raise Failure with this text *)
val not_supported : (string * int * (string * string) option) option -> string -> string option

(** [location_url url location]: where the page [url] redirects to. Raises Failure.
    [redirection_error proxy url]: why it can't be followed, or None *)
val site_url : Url.url -> string
val host_header : Url.url -> string
val location_url : Url.url -> string -> Url.url
val redirection_error : (string * int * (string * string) option) option -> Url.url -> error option

val get_page : request -> content_handler -> (unit -> unit) -> (error -> unit) -> unit
val wget : ?ferr:(error -> unit) -> request -> (string -> unit) -> unit
val whead : request -> ( (string * string) list -> unit) -> unit
val whead2 : request -> ( (string * string) list -> unit) -> (error -> unit) -> unit

val wget_string : request -> (string -> unit) -> ?ferr:(error -> unit) ->
  (int -> int64 -> unit) -> unit

val split_header : string -> string list
val cut_headers : string list -> (string * (string * string)) list


(** To build a request with parts of an untrusted URL: [escape_path] encodes
    spaces and control characters, [check_host] fails if there is any,
    [clean_header] replaces the ends of line *)
val escape_path : string -> string
val check_host : string -> string
(** its value is not for the log *)
val is_secret_header : string -> bool

(** a request for the log: without its cookies and passwords *)
val request_for_log : string -> string

val clean_header : string -> string

val make_full_request : request -> string
