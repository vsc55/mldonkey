(** TLS, without sockets: see [TcpBufferedSocket.tls_client] and [tls_server] to
    use it. All the functions raise [Failure] in a core that was built without
    GnuTLS, but [available]. *)

(** built with GnuTLS *)
val available : bool

(** a connection *)
type t

(** the certificate of a server, and its key *)
type credentials

(** [client host]: its certificate must be of an authority that the system
    trusts (or the file SSL_CERT_FILE), and of this name or IP address *)
val client : string -> t

val server : credentials -> t

(** [credentials certificate key]: the PEM files, that can be the same one *)
val credentials : string -> string -> credentials

(** [self_signed names days]: a PEM with a new certificate and its key *)
val self_signed : string list -> int -> string

(** what arrives *)
val feed : t -> bytes -> int -> int -> unit

(** nothing else will arrive *)
val eof : t -> unit

type progress =
| Done
| More    (** it needs more data *)
| Failed  (** see [error] and [problems] *)

val handshake : t -> progress

type read =
| Read of int
| Nothing        (** it needs more data *)
| End            (** the other side said that it has finished *)
| Read_failed    (** also if it was cut without saying it *)

val read : t -> bytes -> int -> int -> read

(** false: it failed *)
val write : t -> bytes -> int -> int -> bool

(** [output t s pos len]: copies what has to be sent, [len] bytes at most *)
val output : t -> bytes -> int -> int -> int

(** how much of the output was sent *)
val sent : t -> int -> unit

(** the size of the output *)
val to_send : t -> int

(** says that nothing else will be sent: see [output] *)
val bye : t -> unit

(** why it failed *)
val error : t -> string

type problem =
| Unknown_authority
| Self_signed
| Expired
| Not_valid_yet
| Another_name
| Other_problem

(** why the certificate is not accepted: an empty list if it failed for another reason *)
val problems : t -> problem list

val string_of_problems : problem list -> string

(** it can't be used after this *)
val free : t -> unit
