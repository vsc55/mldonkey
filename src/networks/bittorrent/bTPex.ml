(** The exchange of peers (ut_pex, BEP 11): the clients of a torrent tell the others
  which ones they are connected with. This module makes and reads the messages.

  The addresses that arrive can be false: see [parse] for the ones that are taken.
  The ranges and the ports are in docs/protocols/bittorrent-pex.md, change them there too. *)

open BigEndian
open Md4

(* in our handshake: the number of the messages that we get *)
let message_id = 2

(* The rules of BEP 11: a message each minute at most, with 50 peers added and 50
  dropped. The first one can have more *)
let send_interval = 60
let max_peers = 50
let max_received_peers = 100

(* some seconds less than the minute, a message can arrive late and the next one not *)
let receive_interval = 45

(* flag of a peer: it accepts connections, we connected to it *)
let flag_reachable = 0x10

(* link-local, shared by the clients of a provider, and for documentation and tests *)
let special_ip ip =
  match Ip.to_ints ip with
  | 169, 254, _, _ | 192, 0, (0 | 2), _ | 198, (18 | 19), _, _
  | 198, 51, 100, _ | 203, 0, 113, _ -> true
  | 100, n, _, _ -> n >= 64 && n < 128
  | _ -> false

(** An address of a local network is only for the clients of a local network *)
let can_share ip other =
  Ip.other_host ip && not (special_ip ip) && (not (Ip.local_ip ip) || Ip.local_ip other)

(* when the last message of each address in each torrent was taken *)
let received : (Sha1.t * Ip.t, int) Hashtbl.t = Hashtbl.create 100

(** Can we take a message now? It is not for each connection, a client could
  connect again to send more *)
let can_receive torrent ip now =
  match (try Some (Hashtbl.find received (torrent, ip)) with Not_found -> None) with
  | Some time when time <= now && now < time + receive_interval -> false
  | _ -> Hashtbl.replace received (torrent, ip) now; true

(** Forget the ones that can send again *)
let clean_received now =
  let old = Hashtbl.fold (fun key time old ->
    if time <= now && now < time + receive_interval then old else key :: old) received [] in
  List.iter (Hashtbl.remove received) old

let rec take n = function
  | x :: tail when n > 0 -> x :: take (n-1) tail
  | _ -> []

let compact peers =
  let b = Buffer.create 300 in
  List.iter (fun (ip, port) ->
    let (i1, i2, i3, i4) = Ip.to_ints ip in
    List.iter (buf_int8 b) [i1; i2; i3; i4];
    buf_int16 b port) peers;
  Buffer.contents b

(** The next message for a client.
  @param sent the peers that it knows from us
  @param current the peers that are connected now, with their flags
  @return None if nothing changed, or the message and the peers that it knows then *)
let message sent current =
  let current = List.sort_uniq (fun (p1, _) (p2, _) -> compare p1 p2) current in
  let added = take max_peers (List.filter (fun (p, _) -> not (List.mem p sent)) current) in
  let dropped = take max_peers (List.filter (fun p -> not (List.mem_assoc p current)) sent) in
  if added = [] && dropped = [] then None
  else
    let flags = Buffer.create max_peers in
    List.iter (fun (_, flag) -> buf_int8 flags flag) added;
    let added = List.map fst added in
    let payload = Bencode.encode (Bencode.Dictionary [
      "added", Bencode.String (compact added);
      "added.f", Bencode.String (Buffer.contents flags);
      "dropped", Bencode.String (compact dropped) ]) in
    Some (payload, added @ List.filter (fun p -> not (List.mem p dropped)) sent)

(** The peers of a message that we can try. Only one for each address: with many ports
  of one host, we would attack it for the one that sends them.
  @param low_ports take also the ports below 1024, usually of other services
  @param sender the address of the client that sends it *)
let parse ?(low_ports = false) sender payload =
  let first_port = if low_ports then 1 else 1024 in
  match (try Bencode.decode payload with _ -> Bencode.List []) with
  | Bencode.Dictionary list ->
      (match (try List.assoc "added" list with Not_found -> Bencode.List []) with
      | Bencode.String s ->
          let n = min max_received_peers (String.length s / 6) in
          let rec iter i peers =
            if i >= n then List.rev peers
            else
              let get k = get_int8 s (i*6 + k) in
              let ip = Ip.of_ints (get 0, get 1, get 2, get 3) in
              let port = get_int16 s (i*6 + 4) in
              iter (i+1)
                (if port >= first_port && can_share ip sender && not (List.mem_assoc ip peers)
                 then (ip, port) :: peers else peers) in
          iter 0 []
      | _ -> [])
  | _ -> []
