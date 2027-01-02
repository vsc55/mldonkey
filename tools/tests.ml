
open Printf

let pr fmt = ksprintf print_endline fmt

let failures = ref 0

let test ?n ?s f =
  try
    f ()
  with
    exn -> 
      let msg = match s,n with
      | Some s, Some n -> sprintf " %d %S" n s
      | Some s, None -> sprintf " %S" s
      | None, Some n -> sprintf " %d" n
      | None, None -> ""
      in
      incr failures;
      pr "Test%s failed: %s" msg (Printexc2.to_string exn)

let test1 ?n ?s f x = test ?n ?s (fun () -> f x)

(* [f] gets a function that says how many lines were logged until now *)
let count_log_lines f =
  let name = Filename.temp_file "mldonkey_test" ".log" in
  Printf2.log_to_file (open_out name);
  let finish () = Printf2.log_to_file stderr; Sys.remove name in
  let lines () = List.length (String2.split (File.to_string name) '\n') - 1 in
  let r = try f lines with e -> finish (); raise e in
  finish ();
  r

let magnet s =
  let magnet = CommonTypes.parse_magnet_url s in
  pr "name: %S" magnet#name;
  begin match magnet#size with Some size -> pr "size: %Ld" size | None -> () end;
  pr "uids:";
  List.iter (fun x -> pr "  %s" (CommonTypes.string_of_uid x)) magnet#uids;
  pr ""

let test_magnet () =
  let t s = test1 ~s magnet s in
  t "magnet:?xt=urn:tree:tiger:UXNWMYERN37HJNXB7V6KDJKZXMFBIQAGMDMYDBY&dn=DCPlusPlus-0.4032.exe";
  t "magnet:?xt=urn:ed2k:354B15E68FB8F36D7CD88FF94116CDC1&xl=10826029&dn=mediawiki-1.15.1.tar.gz&xt=urn:tree:tiger:7N5OAMRNGMSSEUE3ORHOKWN4WWIQ5X4EBOOTLJY&xt=urn:btih:QHQXPYWMACKDWKP47RRVIV7VOURXFE5Q&tr=http%3A%2F%2Ftracker.example.org%2Fannounce.php%3Fuk%3D1111111111%26&as=http%3A%2F%2Fdownload.wikimedia.org%2Fmediawiki%2F1.15%2Fmediawiki-1.15.1.tar.gz&xs=http%3A%2F%2Fcache.example.org%2FXRX2PEFXOOEJFRVUCX6HMZMKS5TWG4K5&xs=dchub://example.org";
  t "magnet:?xt=urn:ed2k:31D6CFE0D16AE931B73C59D7E0C089C0&xl=0&dn=zero_len.fil&xt=urn:bitprint:3I42H3S6NNFQ2MSVX7XZKYAYSCX5QBYJ.LWPNACQDBZRYXW3VHJVCJ64QBZNGHOHHHZWCLNQ&xt=urn:md5:D41D8CD98F00B204E9800998ECF8427E";
  ()

let test_shorten () =
  let orig = "привет" in
  for i = 0 to 100 do
    test ~n:i ~s:"shorten" begin fun () ->
      let s = DcGlobals.shorten_string orig i in
      assert (s = String.sub orig 0 (min (String.length orig) (i*2)))
    end
  done;
  ()

let test_dc_parse () =
  let t x s =
    test ~s (fun () -> 
      match DcProtocol.dc_parse false s with 
      | DcProtocol.UnknownReq _ -> assert (not x)
      | _ -> assert x)
  in
  t true "$ADCGET list /shared1/ 0 -1";
  t true "$ADCGET file TTH/ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789012 1332982893 9194387";
  t false "$ADCGET tthl q 0 -1"

let test_hmac_md5 () =
  test ~s:"HMAC-MD5" begin fun () ->
    let t k c s = Mailer.hmac_md5 k c = Md4.Base16.of_string 16 s in
    assert (t (String.make 16 '\x0B') "Hi There" "9294727a3638bb1c13f48ef8158bfc9d");
    assert (t "Jefe" "what do ya want for nothing?" "750c783e6ab0b503eaa86e310a5db738");
    assert (t (String.make 16 '\xAA') (String.make 50 '\xDD') "56be34521d144c88dbb8c733f0e8b3f6");
  end

let test_http_origin () =
  let module H = Http_server in
  let t s ?allowed_hosts expected host headers =
    test ~s:("HTTP origin: " ^ s) (fun () ->
      assert (H.request_origin ?allowed_hosts host headers = expected)) in
  let us = "127.0.0.1:4080" in
  t "same Origin" H.Same_site us ["Origin", "http://127.0.0.1:4080"];
  t "same Referer" H.Same_site us ["Referer", "http://127.0.0.1:4080/submit?q=vd"];
  t "header case" H.Same_site "LocalHost:4080" ["REFERER", "http://localhost:4080/"];
  t "IPv6" H.Same_site "[::1]:4080" ["Origin", "http://[::1]:4080"];
  t "other Origin" H.Other_site us ["Origin", "http://evil.example"];
  t "other port" H.Other_site us ["Origin", "http://127.0.0.1:8080"];
  t "null Origin" H.Other_site us ["Origin", "null"];
  t "Origin before Referer" H.Other_site us
    ["Referer", "http://127.0.0.1:4080/"; "Origin", "http://evil.example"];
  t "our address in the path" H.Other_site us
    ["Referer", "http://evil.example/http://127.0.0.1:4080/"];
  t "our address as user" H.Other_site us ["Referer", "http://127.0.0.1:4080@evil.example/"];
  t "longer host name" H.Other_site us ["Referer", "http://127.0.0.1:4080.evil.example/"];
  t "no header" H.Unknown_site us [];
  t "empty Referer" H.Unknown_site us ["Referer", ""];
  t "no Host" H.Unknown_site "" [];
  t "no Host, empty Origin" H.Other_site "" ["Origin", "http:///"];
  t "fetch same-origin" H.Same_site us ["Sec-Fetch-Site", "same-origin"];
  t "fetch cross-site" H.Unknown_site us ["Sec-Fetch-Site", "cross-site"];
  t "fetch same-site" H.Unknown_site us ["Sec-Fetch-Site", "same-site"];
  t "fetch none" H.Unknown_site us ["Sec-Fetch-Site", "none"];
  t "Origin before fetch" H.Other_site us
    ["Sec-Fetch-Site", "same-origin"; "Origin", "http://evil.example"];
  t "DNS rebinding" H.Other_site "evil.example:4080" ["Origin", "http://evil.example:4080"];
  t "allowed host" H.Same_site ~allowed_hosts:["nas.example"] "nas.example"
    ["Origin", "https://NAS.example"]

let test_shell_urls () =
  test ~s:"shell:// URLs disabled" begin fun () ->
    let file = Filename.temp_file "mldonkey_test" "" in
    Sys.remove file;
    let kind = "test" in
    CommonWeb.add_web_kind kind "test" (fun _ _ -> ());
    let refused =
      try
        CommonWeb.load_url true { CommonTypes.kind = kind; period = 0; state = None;
          url = "shell://" ^ Url.encode ("echo > " ^ Filename.quote file) };
        false
      with Failure _ -> true in
    let created = Sys.file_exists file in
    if created then Sys.remove file;
    assert (refused && not created)
  end;
  test ~s:"allow_shell_urls can't be set" begin fun () ->
    let set v =
      try
        CommonInteractive.set_fully_qualified_options "allow_shell_urls" v ();
        true
      with Failure _ -> false in
    assert (not (set "true"));
    assert (set "false");
    assert (not (Options.(!!) CommonOptions.allow_shell_urls))
  end

let test_log_passwords () =
  let t s expected =
    test ~s:("log passwords: " ^ s) (fun () ->
      let r = Printf2.hide_passwords s in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let same s = t s s in
  t "http://ana:secret@host/a" "http://ana:***@host/a";
  t "ftp://ana:se:cr@et@host:21/a@b and ssh://x:y@z" "ftp://ana:***@host:21/a@b and ssh://x:***@z";
  t "http://:p@h" "http://:***@h";
  t "(http://a:@h)" "(http://a:***@h)";
  List.iter same [""; ":"; "://"; "a://"; "x:/"; "http://host/"; "http://host:80/a:b@c"; "http://ana@host/";
    "http://host:80 mail a@b"; "12:30:05 a@b"; "http://[::1]:80/"; "http://h:1/http"];
  test ~s:"log passwords: request" (fun () ->
    let r = Http_client.request_for_log
      "GET /a HTTP/1.0\r\nHost: h:80\r\ncookie: k=v\r\nAuthorization: Basic eA==\r\n\r\n" in
    let expected = "GET /a HTTP/1.0\\r\\nHost: h:80\\r\\ncookie: (hidden)\\r\\nAuthorization: (hidden)\\r\\n\\r\\n" in
    if r <> expected then failwith r)

let test_torrent_names () =
  let open Bencode in
  let torrent ?encoding ?(info = []) name =
    let info = Dictionary (List.sort compare (info @
      ["name", String name; "piece length", Int 262144L; "pieces", String (String.make 20 'x')])) in
    info, encode (Dictionary ((match encoding with
      | None -> []
      | Some e -> ["encoding", String e]) @ ["info", info])) in
  let decode ?encoding ?info name =
    let info, s = torrent ?encoding ?info name in
    let id, t = BTTorrent.decode_torrent s in
    if id <> Md4.Sha1.string (encode info) then failwith "wrong info hash";
    t in
  let t s expected f =
    test ~s:("torrent names: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let name ?encoding ?(info = []) s =
    (decode ?encoding ~info:(("length", Int 1L) :: info) s).BTTypes.torrent_name in
  t "normal" "Some name.v1..iso" (fun () -> name "Some name.v1..iso");
  t "parent directory" ".._.._etc_passwd" (fun () -> name "../../etc/passwd");
  t "absolute" "_etc_passwd" (fun () -> name "/etc/passwd");
  t "backslash" ".._x" (fun () -> name "..\\x");
  t "only .." "__" (fun () -> name "..");
  t "only ." "_" (fun () -> name ".");
  t "NUL" "a_b" (fun () -> name "a\000b");
  t "name.utf-8" ".._x" (fun () -> name ~info:["name.utf-8", String "../x"] "good");
(* "../x" after the conversion; without iconv the name isn't converted *)
  let utf7 = "+AC4ALgAv-x" in
  let has_utf7 = Charset.safe_convert "UTF-7" utf7 = "../x" in
  if not has_utf7 then pr "no iconv: names with a charset not tested";
  t "charset" (if has_utf7 then ".._x" else utf7) (fun () -> name ~encoding:"UTF-7" utf7);
  let files ?encoding paths =
    try
      let file path = Dictionary ["length", Int 1L; "path", List (List.map (fun s -> String s) path)] in
      let t = decode ?encoding ~info:["files", List (List.map file (paths @ [["last"]]))] "dir" in
      String.concat " " (List.map fst t.BTTypes.torrent_files)
    with Failure _ -> "refused" in
  t "files" "a/b c last" (fun () -> files [["a"; "b"]; ["c"]]);
  t "files, .." "refused" (fun () -> files [["a"; ".."; "b"]]);
  t "files, separator" "a_.._b last" (fun () -> files [["a/../b"]]);
  t "files, charset" "a/b last" (fun () -> files ~encoding:"UTF-8" [["a"; "b"]]);
  t "files, the same name" "a_b a_b (1) d/x.y.z d/x.y (1).z .h .h (1) last last (1)" (fun () ->
    files [["a/b"]; ["a\\b"]; ["d"; "x.y.z"]; ["d"; "x.y.z"]; [".h"]; [".h"]; ["last"]]);
  t "files, a name that has the number" "a.b a (2).b a (1).b last" (fun () ->
    files [["a.b"]; ["a.b"]; ["a (1).b"]]);
  t "files, file and directory" "a (1) a/b/c a/b (1) last" (fun () -> files [["a"]; ["a"; "b"; "c"]; ["a"; "b"]]);
  t "files, padding" ".pad/1 x .pad/1 last" (fun () -> files [[".pad"; "1"]; ["x"]; [".pad"; "1"]]);
  let sizes ?(piece = 262144L) ?(pieces = 1) info =
    try
      let info = Dictionary (List.sort compare (info @ ["name", String "x"; "piece length", Int piece;
        "pieces", String (String.make (20 * pieces) 'x')])) in
      let _, t = BTTorrent.decode_torrent (encode (Dictionary ["info", info])) in
      sprintf "%Ld in %d" t.BTTypes.torrent_length (Array.length t.BTTypes.torrent_pieces)
    with Failure _ -> "refused" in
  let length n = ["length", Int n] in
  let file n = Dictionary ["length", Int n; "path", List [String (Int64.to_string n)]] in
  t "sizes" "262144 in 1|262145 in 2|3 in 1|refused|refused|refused|refused|refused|refused|refused" (fun () ->
    String.concat "|" [
      sizes (length 262144L);
      sizes ~pieces:2 (length 262145L);
      sizes ["files", List [file 1L; file 2L]];
      sizes (length 262145L);
      sizes ~pieces:2 (length 262144L);
      sizes (length 0L);
      sizes ~piece:0L (length 1L);
      sizes ~piece:(-5L) (length 1L);
      sizes ~piece:1L (length Int64.max_int);
      sizes ["files", List [file 5L; file (-4L)]]]);
  t "sizes, sum too large" "refused" (fun () ->
    sizes ["files", List [file Int64.max_int; file Int64.max_int; file 3L]]);
  t "files, path.utf-8 in some" "refused" (fun () ->
    sizes ["files", List [file 1L;
      Dictionary ["length", Int 2L; "path", List [String "a"]; "path.utf-8", List [String "a"]]]]);
  t "files, .. after the conversion" (if has_utf7 then "refused" else utf7 ^ " last")
    (fun () -> files ~encoding:"UTF-7" [[utf7]])

(* one that is defined twice is sent and saved twice *)
let test_options_twice () =
  let twice file =
    let names = List.sort compare (List.map (fun o -> o.Options.option_name)
      (Options.simple_options "" file true)) in
    let rec iter = function
      | a :: (b :: _ as tail) -> if a = b then a :: iter tail else iter tail
      | _ -> [] in
    iter names in
  let t name files =
    test ~s:("options defined twice: " ^ name) (fun () ->
      match List.concat (List.map twice files) with
      | [] -> ()
      | l -> failwith (String.concat " " l)) in
  t "core" [CommonOptions.downloads_ini];
  CommonNetwork.networks_iter_all (fun n ->
    t n.CommonTypes.network_name n.CommonTypes.network_config_file)

let test_tracker_counters () =
  let module T = BTTracker in
  let id c = Md4.Sha1.direct_of_string (String.make 20 c) in
  let peer c complete active = { T.peer_id = id c; peer_ip = Ip.of_string "192.0.2.1"; peer_port = 1;
    peer_key = "k"; peer_complete = complete; peer_active = BasicSocket.last_time () - active } in
  test ~s:"tracker: the peers that are forgotten are not counted" (fun () ->
    let tracker = T.new_tracker (id 'z') in
    List.iter (fun p ->
        Hashtbl.add tracker.T.tracker_table p.T.peer_id p; Fifo.put tracker.T.tracker_peers p)
      [peer 'a' true 0; peer 'b' true 4000; peer 'c' false 0; peer 'd' false 0; peer 'e' false 4000];
    let before = T.count_peers tracker in
    T.clean_tracker_timer ();
    let after = T.count_peers tracker in
    assert (before = (2, 3) && after = (1, 2)))

let test_dht () =
  let module D = BT_DHT in
  let module K = Kademlia in
  let module B = Bencode in
  let t s expected f =
    test ~s:("DHT: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let id c = K.H.direct_of_string (String.make 20 c) in
  let addr s port = Ip.of_string s, port in
  let refused f = try ignore (f ()); "accepted" with _ -> "refused" in
  let query ?(id = String.make 20 'a') ?(port = 6881L) name = refused (fun () ->
    D.parse_query_exn name ["id", B.String id; "target", B.String (String.make 20 'b');
      "info_hash", B.String (String.make 20 'c'); "port", B.Int port; "token", B.String "x"]) in
  t "queries" "accepted accepted refused refused refused refused" (fun () ->
    String.concat " " [query "find_node"; query "announce_peer"; query ~id:"short" "ping";
      query ~port:0L "announce_peer"; query ~port:65536L "announce_peer"; query ~port:(-1L) "announce_peer"]);
  let nodes = [id 'a', addr "192.0.2.1" 1; id 'b', addr "127.0.0.1" 1; id 'c', addr "192.0.2.2" 0] in
  t "nodes and peers of a reply" "192.0.2.1:1 192.0.2.3:5" (fun () ->
    let peer (ip, port) = B.String (D.make_peer (ip, port)) in
    match D.parse_response_exn (D.GetPeers (id 'x')) ["id", B.String (String.make 20 'z');
      "token", B.String "t"; "nodes", B.String (D.make_nodes nodes);
      "values", B.List [B.String "an IPv6 address...."; peer (addr "192.0.2.3" 5); peer (addr "0.0.0.0" 5)]] with
    | _, D.Peers (_, peers, nodes) ->
        String.concat " " (List.map K.show_addr (List.map snd nodes @ peers))
    | _ -> "other");
  t "a node that works is not replaced" "192.0.2.1:1 192.0.2.1:1 192.0.2.9:1" (fun () ->
    let table = K.create () in
    let ping _ _ = () in
    let show () = String.concat " " (List.map (fun n -> K.show_addr n.K.addr) (K.all_nodes table)) in
    K.update ping table K.Good (id 'a') (addr "192.0.2.1" 1);
    let a = show () in
    K.update ~replace:false ping table K.Good (id 'a') (addr "192.0.2.9" 1);
    let b = show () in
    K.update ping table K.Good (id 'a') (addr "192.0.2.9" 1);
    String.concat " " [a; b; show ()]);
  t "limits of the stored peers" "500 5000" (fun () ->
    let h = Hashtbl.create 10 in
    for i = 1 to 600 do D.M.store_peer h (id 'a') (addr "192.0.2.1" i) done;
    let peers = D.Peers.cardinal (Hashtbl.find h (id 'a')) in
    for i = 1 to 6000 do D.M.store_peer h (Md4.Sha1.string (string_of_int i)) (addr "192.0.2.1" 1) done;
    sprintf "%d %d" peers (Hashtbl.length h));
  t "tokens" "true false false" (fun () ->
    let secret = D.Secret.create 600 in
    let a = addr "192.0.2.1" 1 in
    let token = D.make_token a (id 'a') (D.Secret.get secret) in
    sprintf "%b %b %b" (D.valid_token a (id 'a') secret token)
      (D.valid_token a (id 'b') secret token)
      (D.valid_token (addr "192.0.2.2" 1) (id 'a') secret token))

let test_donkey () =
  let module G = DonkeyGlobals in
  let module S = DonkeyProtoServer in
  let t s expected f =
    test ~s:("eDonkey: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  t "nested searches" "accepted refused" (fun () ->
    let query n =
      let s = "\022" ^ String.concat "" (Array.to_list (Array.make n "\000\000")) ^
        String.concat "" (Array.to_list (Array.make (n + 1) "\004")) in
      try ignore (S.Query.parse (String.length s) s); "accepted" with Failure _ -> "refused" in
    query 500 ^ " " ^ query 5000);
  t "list of files" "1 2 3" (fun () ->
    let file port = { CommonTypes.f_md4 = Md4.Md4.null; f_ip = Ip.localhost; f_port = port; f_tags = [] } in
    let b = Buffer.create 100 in
    Buffer.add_char b '\051';
    S.QueryReply.write b [file 1; file 2; file 3];
    let s = Buffer.contents b in
    String.concat " " (List.map (fun f -> string_of_int f.CommonTypes.f_port)
      (S.QueryReply.parse (String.length s) s)));
  t "size of the results" "5 6482409472 6482409472 6482409472 6482409472 none" (fun () ->
    let open CommonTypes in
    let size n tags =
      let tag (name, value) = { tag_name = name; tag_value = value } in
      match DonkeyComplexOptions.result_of_file (Md4.Md4.string (sprintf "size %d" n))
        (tag (Field_Filename, String "a") :: List.map tag tags) with
      | Some r -> Int64.to_string (CommonResult.IndexedResults.get_result r).result_size
      | None -> "none" in
    let low = Field_Size, Uint64 2187442176L in
    String.concat " " (List.mapi size [
      [Field_Size, Uint8 5];
      [low; Field_Size_Hi, Uint8 1];
      [low; Field_Size_Hi, Uint64 1L];
      [Field_Size_Hi, Uint64 1L; low];
      [Field_Size, Uint64 6482409472L];
      [low; Field_Size_Hi, Uint64 0x80000000L]]));
  t "hashes of the blocks" "1 1 2 2" (fun () ->
    String.concat " " (List.map (fun (size, n) ->
      match G.verification_of_md4s size (Array.make n Md4.Md4.null) with
      | CommonSwarming.Verification a -> string_of_int (Array.length a)
      | _ -> "none") [100L, 1; 9728000L, 2; 9728001L, 2; 19456000L, 3]));
  t "tags of 64 bits and of bytes" "size 6482409472 14, size abc 10, refused" (fun () ->
    let tag s = try
      let tag, pos = DonkeyMftp.get_tag DonkeyMftp.file_common_tags ("??" ^ s) 2 in
      sprintf "%s %s %d" (CommonGlobals.string_of_field tag.CommonTypes.tag_name)
        (match tag.CommonTypes.tag_value with
         | CommonTypes.Uint64 v -> Int64.to_string v
         | CommonTypes.String s -> s
         | _ -> "other") pos
      with _ -> "refused" in
    String.concat ", " (List.map tag [
      "\011\001\000\002\000\184\097\130\001\000\000\000\003";
      "\010\001\000\002\003abcd"; "\010\001\000\002\009abcd"]));
  t "messages of the servers" "| a\n| b_[1m\n| c" (fun () ->
    DonkeyServers.quote_server_message "a\r\nb\027[1m\nc");
  t "one MD4 for each connected client" "false true false" (fun () ->
    let c = G.new_client (DonkeyTypes.Direct_address (Ip.of_string "192.0.2.1", 1)) None in
    let there md4 = string_of_bool (Hashtbl.mem G.connected_clients md4) in
    let md4 = Md4.Md4.string in
    G.add_connected_client c (md4 "a");
    G.add_connected_client c (md4 "b");
    let r = there (md4 "a") ^ " " ^ there (md4 "b") in
    G.remove_connected_client c;
    r ^ " " ^ there (md4 "b"));
(* the old client: seconds connected, result of its identity check, its key *)
  let takes name expected ?owner (seconds, verified, old_key) =
    t ("same MD4, " ^ name) (string_of_bool expected) (fun () ->
      let client n =
        let c = G.new_client (DonkeyTypes.Direct_address (Ip.of_string "192.0.2.1", n)) None in
        c.DonkeyTypes.client_md4 <- Md4.Md4.string name;
        c in
      let prove c key =
        c.DonkeyTypes.client_public_key <- Some key;
        c.DonkeyTypes.client_sui_verified <- Some true in
      (match owner with
      | Some key ->
          let c = client 2 in
          prove c key;
          G.remember_md4_key c
      | None -> ());
      let old = client 3 and c = client 4 in
      old.DonkeyTypes.client_connect_time <- BasicSocket.last_time () - seconds;
      old.DonkeyTypes.client_public_key <- old_key;
      old.DonkeyTypes.client_sui_verified <- verified;
      prove c "mine";
      string_of_bool (G.takes_md4 c old)) in
  takes "the same client" true (5, Some true, Some "mine");
  takes "both prove it" false (500, Some true, Some "other");
  takes "both prove it, the first owner comes back" true ~owner:"mine" (500, Some true, Some "other");
  takes "another one was the owner" false ~owner:"other" (500, None, None);
  takes "the old one is being checked" false (5, None, Some "other");
  takes "the old one doesn't prove it" true (500, None, None);
  takes "the old one failed" true (5, Some false, Some "other");
  t "keys of the clients" "true false true false true" (fun () ->
    Hashtbl.clear G.md4_keys;
    let now = BasicSocket.last_time () in
    let md4 n = Md4.Md4.string (string_of_int n) in
    let there n = string_of_bool (G.find_md4_key (md4 n) <> None) in
    for i = 1 to G.max_md4_keys do G.add_md4_key (md4 i) "key" (now - 20000 + i) done;
    G.add_md4_key (md4 1) "key" now; (* seen again: it is not the oldest one now *)
    G.add_md4_key (md4 0) "key" now;
    let full = there 1 ^ " " ^ there 2 ^ " " ^ there 0 in
    let few = Hashtbl.length G.md4_keys < G.max_md4_keys in
    G.add_md4_key (md4 3) "key" (now - G.md4_key_life - 1);
    let old = there 3 in
    Hashtbl.clear G.md4_keys;
    sprintf "%s %s %b" full old few)

(* the signatures were calculated without Crypto++: they have to be the same ones
   in all the programs *)
let test_secure_identity () =
  if Autoconf.donkey_sui_works () then begin
    let module S = DonkeySui.SUI in
    let hex s = String.concat "" (List.map (fun c -> sprintf "%02x" (int_of_char c))
      (Array.to_list (Array.init (String.length s) (String.get s)))) in
    let public = S.load_key "MIIBCQIBADANBgkqhkiG9w0BAQEFAASB9DCB8QIBAAIxAOmgwdF+\
      wxosn53O+9ZRGjHVjr5kyNq096Dkz7JlPMrWp9TtEtfjwYuuKqt91SypHQIBEQIwUnT5HMNT6x7O\
      7GcrtQ2Qxktfjn3siW0Lbgnk5xijfME85P+QarWm3tGKOUrXdpZxAhkA9RBPXIsEhP3ALctHGpp3\
      UUYMGQ4lllktAhkA9A3NHGm+ZGAQc6MH5EacGGvBmsZNG6WxAhhWfjogqYkf4RamwDc2kN7RZARF\
      FA1EH3kCGQDlsqLtkLMxS1rHMAdtb6H43eNkfmawm/ECGQCOT9Qt1QbX1rW1/ZZ2Fu7nzgnyQw9B\
      Zv8=" in
    let sign key ip_type ip = S.create_signature key (String.length key) 0x01020304L ip_type ip in
    let ip = 0x010200c0L (* 192.0.2.1 *) in
    test ~s:"signature" (fun () ->
      assert (hex (sign "key" 0 0L) = "1da5188c89cf2d8870d99d7e02feaede6443652421e9711b\
        fe4a8175abaea87d91da603c2f3ee8f2be78771dd94de4f4"));
    test ~s:"signature with the address" (fun () ->
      assert (hex (sign "key" 10 ip) = "2304d8b69105835c330a9e6c42c6ca90a92e8fd0e69ea885\
        3c05ab145f065bdae9dcfed2bbc1dfe4317657abe6eb4520"));
    test ~s:"check of a signature" (fun () ->
      let s = sign public 10 ip in
      let right challenge = S.verify_signature public (String.length public) s
        (String.length s) challenge 10 ip in
      assert (right 0x01020304L && not (right 0x04030201L)))
  end

(* files of others: the core reads their headers, and it can't stop for that *)
let test_media () =
  let t name expected data =
    test ~s:("media: " ^ name) (fun () ->
      let file = Filename.temp_file "mld" ".test" in
      Pervasives.at_exit (fun () -> try Sys.remove file with _ -> ());
      let oc = open_out_bin file in
      data oc;
      close_out oc;
      let start = Unix.gettimeofday () in
      let result = match CommonMultimedia.get_info file with
        | CommonTypes.AVI a -> sprintf "avi %dx%d" a.CommonTypes.avi_width a.CommonTypes.avi_height
        | CommonTypes.MP3 (t, i) -> sprintf "mp3 %s %d" t.Mp3tag.Id3v1.title i.Mp3tag.bitrate
        | CommonTypes.OGG l -> sprintf "ogg %d" (List.length l)
        | _ -> "unknown" in
      let seconds = Unix.gettimeofday () -. start in
      Sys.remove file;
      if result <> expected then failwith result;
      if seconds > 1. then failwith (sprintf "%.1f seconds" seconds)) in
  let int32 n = String.init 4 (fun i -> char_of_int ((n lsr (8 * i)) land 255)) in
  let zeros n = String.make n '\000' in
  let avi_start = "RIFF" ^ int32 100000 ^ "AVI LIST" in
  let list data = int32 (String.length data) ^ data in
  let video = "strh" ^ zeros 4 ^ "vidsXVID" ^ zeros 44 ^ "\128\002\224\001" in
  t "avi" "avi 640x480" (fun oc ->
    output_string oc (avi_start ^ list ("hdrlavih" ^ zeros 64 ^ list ("strl" ^ video))));
(* the end of the first header is read twice: there is another one there, that has
   the next pair inside *)
  t "avi with nested lists" "unknown" (fun oc ->
    let rec pair n =
      if n = 0 then String.make 200 '\001' else
      let inside = pair (n - 1) in
      int32 80 ^ "hdrlavih" ^ zeros 64 ^ int32 4 ^ "junkjunk" ^
      int32 (String.length inside) ^ "hdrlavih" ^ zeros 64 ^ inside in
    output_string oc (avi_start ^ pair 40));
  let tag title = "TAG" ^ title ^ zeros (125 - String.length title) in
  let frame = "\255\251\144\000" ^ zeros 1000 in
  t "mp3" "mp3 song 128" (fun oc -> output_string oc (frame ^ tag "song"));
  t "mp3 with a picture" "mp3 song 128" (fun oc ->
    output_string oc ("ID3\003\000\000\000\127\127\127" ^ String.make 2097151 '\001' ^
      frame ^ tag "song"));
  t "mp3 without sound" "unknown" (fun oc ->
    for _i = 1 to 300 do output_string oc (zeros 1000000) done;
    output_string oc (tag "song"));
  let stream = "OggS" ^ zeros 24 ^ "\001text\000\000\000\000" in
  t "ogg" "ogg 3" (fun oc -> for _i = 1 to 3 do output_string oc stream done; output_string oc "OggS");
  t "ogg with many streams" "ogg 100" (fun oc ->
    for _i = 1 to 3000000 do output_string oc stream done)

let test_other_host () =
  let t expected ip =
    test ~s:("other host: " ^ ip) (fun () ->
      assert (Ip.other_host (Ip.of_string ip) = expected)) in
  List.iter (t false) ["127.0.0.1"; "127.0.0.2"; "127.1.2.3"; "127.255.255.255";
    "0.0.0.0"; "0.1.2.3"; "224.0.0.1"; "239.255.255.250"; "255.255.255.255"];
(* private trackers of the local network are allowed *)
  List.iter (t true) ["192.0.2.1"; "126.0.0.1"; "128.0.0.1"; "192.168.1.1"; "10.0.0.1"]

let test_ip_of_string () =
  let t expected s =
    test ~s:("IP of " ^ s) (fun () ->
      let ip = try Some (Ip.to_string (Ip.of_string s)) with Not_found -> None in
      assert (ip = expected)) in
  List.iter (fun ip -> t (Some ip) ip) ["0.0.0.0"; "192.0.2.1"; "255.255.255.255"];
  t (Some "192.0.2.1") " 192.0.2.1 \r\n";
  t (Some "1.2.3.4") "001.02.003.4";
  List.iter (t None) [""; "."; "1.2.3"; "1.2.3."; "1.2.3.4."; "1.2.3.4.5"; "1..3.4";
    "256.0.0.1"; "126.256.0.1"; "1.2.3.999"; "1.2.3.0004"; "-1.2.3.4"; "1.2.3.4x";
    "10.0.0.1.example.com"; "1.2.3.4:80"; "1.2.3.4\0005"; "1 .2.3.4"];
  test ~s:"a name that starts like an IP" (fun () ->
    assert (Ip.addr_of_string "10.0.0.1.example.com" = Ip.AddrName "10.0.0.1.example.com"));
  let mask n = Ip.to_string (Ip.mask_of_shift n) in
  test ~s:"network masks" (fun () ->
    assert (List.map mask [0; 1; 8; 24; 32; 33; 64; 100; -1] =
      ["0.0.0.0"; "128.0.0.0"; "255.0.0.0"; "255.255.255.0"; "255.255.255.255";
       "255.255.255.255"; "255.255.255.255"; "255.255.255.255"; "0.0.0.0"]))

let test_announced_ip () =
  let t s expected peer args =
    test ~s:("address given to the tracker: " ^ s) (fun () ->
      let r = Ip.to_string (BTTracker.announced_ip (Ip.of_string peer) args) in
      if r <> expected then failwith r) in
  let internet = "192.0.2.1" and local = "192.168.1.5" in
  t "nothing" internet internet ["port", "1"];
  t "nothing, local network" local local [];
  t "another one" internet internet ["ip", "198.51.100.7"];
  t "another one in localip" internet internet ["localip", "198.51.100.7"; "natmapped", "1"];
  t "not an address" internet internet ["ip", "example.com"];
  t "local network" "198.51.100.7" local ["ip", "198.51.100.7"];
  t "local network, IP and localip" "198.51.100.7" local
    ["localip", "192.168.1.6"; "natmapped", "1"; "ip", "198.51.100.7"];
  t "local network, localip" "192.168.1.6" local ["localip", "192.168.1.6"; "natmapped", "1"];
  t "local network, localip not mapped" local local ["localip", "192.168.1.6"];
  t "local network, not an address" local local ["ip", "example.com"];
  t "local network, null" local local ["ip", "0.0.0.0"];
  t "local network, multicast" local local ["ip", "239.1.1.1"]

let test_mail () =
  let t s expected r =
    test ~s:("mail: " ^ s) (fun () ->
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let data = Mailer.smtp_data in
  t "text" "a.b\r\n\r\nc" (data "a.b\r\n\r\nc");
  t "end of the text" "a\r\n..\r\nMAIL FROM:<x>" (data "a\r\n.\r\nMAIL FROM:<x>");
  t "LF" "a\r\n..\r\nb" (data "a\n.\nb");
  t "CR" "a\r\n..\r\nb" (data "a\r.\rb");
  t "first dot" "..a" (data ".a");
  t "last CR" "a\r\n" (data "a\r");
  let valid s = string_of_bool (Mailer.valid_address s) in
  t "address" "true" (valid "Some One <a.b+c@example.com>");
  t "address with CR LF" "false" (valid "a@example.com\r\nRCPT TO:<x@example.com>");
  t "address with LF" "false" (valid "a@example.com\nx")

let test_valid_peer () =
  let t expected ?(id = Md4.Sha1.null) ip port =
    test ~s:(sprintf "BT peer %s:%d" ip port) (fun () ->
      assert (BTClients.valid_peer id (Ip.of_string ip) port = expected)) in
  t true "192.0.2.1" 6881;
  t true "192.168.1.2" 65535;
  List.iter (fun ip -> t false ip 4001)
    ["127.0.0.1"; "127.0.0.2"; "0.0.0.0"; "224.0.0.1"; "255.255.255.255"];
  List.iter (t false "192.0.2.1") [0; -1; 65536];
  t false ~id:(Options.(!!) BTOptions.client_uid) "192.0.2.1" 6881

let test_exchange_of_peers () =
  let module P = BTPex in
  let ip = Ip.of_string in
  let show l = String.concat " " (List.map (fun (i, port) -> sprintf "%s:%d" (Ip.to_string i) port) l) in
  let t name expected f =
    test ~s:("BT exchange of peers: " ^ name) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "%S" r)) in
  let added l = Bencode.encode (Bencode.Dictionary ["added", Bencode.String (P.compact l)]) in
  let host n = ip (sprintf "1.2.3.%d" n) in
  let internet = ip "8.7.6.5" and lan = ip "192.168.1.9" in
  let parse ?low_ports ?(sender = internet) l = show (P.parse ?low_ports sender (added l)) in
  t "one" "1.2.3.1:6881" (fun () -> parse [host 1, 6881]);
  t "one port for each address" "1.2.3.1:6881 1.2.3.2:1024"
    (fun () -> parse [host 1, 6881; host 1, 8000; host 2, 1024]);
  t "port 0, this host and multicast" ""
    (fun () -> parse ~low_ports:true ~sender:lan [host 1, 0; ip "127.0.0.1", 4001; ip "0.0.0.0", 4001; ip "224.0.0.1", 9]);
  t "a local network from Internet" "" (fun () -> parse [lan, 8000; ip "10.0.0.1", 8000]);
  t "a local network from itself" "10.0.0.1:8000" (fun () -> parse ~sender:lan [ip "10.0.0.1", 8000]);
  t "a port below 1024" "1.2.3.3:1024" (fun () -> parse [host 1, 80; host 2, 1023; host 3, 1024]);
  t "a port below 1024, with the option" "1.2.3.1:80" (fun () -> parse ~low_ports:true [host 1, 80]);
  t "special addresses" "100.63.0.1:2000 100.128.0.1:2000" (fun () ->
    let all = ["169.254.169.254"; "100.64.0.1"; "100.127.255.1"; "192.0.0.1"; "192.0.2.1"; "198.18.0.1";
      "198.19.0.1"; "198.51.100.1"; "203.0.113.1"; "100.63.0.1"; "100.128.0.1"] in
    parse (List.map (fun s -> ip s, 2000) all));
  t "a message each 45 seconds from each address" "true false true true false true true" (fun () ->
    let a = host 1 and b = host 2 and x = Md4.Sha1.null and y = Md4.Sha1.random () in
    (* one after the other, in this order *)
    let r = List.map (fun (torrent, ip, now) ->
      P.clean_received now;
      string_of_bool (P.can_receive torrent ip now))
      [x, a, 1000; x, a, 1044; x, b, 1044; y, a, 1044; x, b, 1088; x, a, 1045; x, a, 100] in
    Hashtbl.clear P.received;
    String.concat " " r);
  t "too many" "100" (fun () ->
    let rec many n = if n = 0 then [] else (host n, 2000 + n) :: many (n-1) in
    string_of_int (List.length (P.parse internet (added (many 200)))));
  List.iter (fun s -> t (sprintf "%S" s) "" (fun () -> show (P.parse internet s)))
    [""; "x"; "de"; "i1e"; "d5:addedi1ee"; "d5:added5:12345e"; "d5:addedlee"; "d5:added999:xe"];
  let message sent current = match P.message sent current with
    | None -> "nothing"
    | Some (payload, sent) -> sprintf "%S %s" payload (show sent) in
  let a = (ip "1.2.3.4", 258) and b = (ip "5.6.7.8", 772) in
  t "the first message" "\"d5:added6:\\001\\002\\003\\004\\001\\0027:added.f1:\\0167:dropped0:e\" 1.2.3.4:258"
    (fun () -> message [] [a, 16]);
  t "the same peer twice" (message [] [a, 16]) (fun () -> message [] [a, 16; a, 16]);
  t "no change" "nothing" (fun () -> message [a] [a, 16]);
  t "nobody" "nothing" (fun () -> message [] []);
  t "one comes and one leaves"
    "\"d5:added6:\\005\\006\\007\\b\\003\\0047:added.f1:\\0007:dropped6:\\001\\002\\003\\004\\001\\002e\" 5.6.7.8:772"
    (fun () -> message [a] [b, 0]);
  t "50 in each message, and the rest in the next one" "50 50 20 nothing" (fun () ->
    let rec many n = if n = 0 then [] else ((host n, 2000 + n), 0) :: many (n-1) in
    let rec iter sent = match P.message sent (many 120) with
      | None -> "nothing"
      | Some (payload, s) ->
          sprintf "%d %s" (List.length (P.parse internet payload)) (iter s) in
    iter []);
  t "an address of a local network" "false true true" (fun () ->
    sprintf "%b %b %b" (P.can_share lan internet) (P.can_share lan (ip "10.1.1.1"))
      (P.can_share internet lan))

let test_bootstrap_nodes () =
  let module O = BTOptions in
  let show l = String.concat " " (List.map (fun (host, port) -> sprintf "%s:%d" host port) l) in
  let t name expected nodes =
    test ~s:("DHT bootstrap nodes: " ^ name) (fun () ->
      let r = O.update_bootstrap_nodes nodes in
      if r <> expected then failwith (show r)) in
  let mine = "dht.example.com", 1234 in
  let defaults = O.default_bootstrap_nodes in
  t "new installation" defaults defaults;
  t "version 1" defaults ["service.ygrek.org.ua", 6881; "router.bittorrent.com", 8991];
  t "version 0" defaults ["router.utorrent.com", 6881; "router.transmission.com", 6881];
  t "one of the user" (mine :: defaults) ["router.bittorrent.com", 8991; mine];
  t "one that is already there" (List.hd defaults :: List.tl defaults)
    [List.hd defaults; "service.ygrek.org.ua", 6881];
  t "only the ones of the user" [mine] [mine];
  t "none" [] []

let test_login () =
  let module U = CommonUserDb in
  let ip = Ip.of_string "192.0.2.1" and other_ip = Ip.of_string "192.0.2.2" in
  U.user2_user_add "test_a" (CommonTypes.Md4_password (Md4.Md4.string "good")) ();
  U.user2_user_add "test_b" (CommonTypes.Md4_password (Md4.Md4.string "good")) ();
  let login ?(ip = ip) ?(user = "test_a") now pass =
    match U.check_login ~now ip user pass with
    | U.Login_accepted -> "ok"
    | U.Login_refused -> "bad"
    | U.Login_blocked n -> string_of_int n in
  let t s expected f =
    test ~s:("login: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %s, expected %s" r expected)) in
  let bad ?ip ?user now n =
    let l = ref [] in
    for _i = 1 to n do l := login ?ip ?user now "wrong" :: !l done;
    String.concat " " (List.rev !l) in
  let t0 = 1_000_000 in
  t "4 failures" "bad bad bad bad" (fun () -> bad t0 4);
  t "accepted after 4 failures" "ok" (fun () -> login t0 "good");
  t "the 5th one blocks" "bad bad bad bad 30" (fun () -> bad t0 5);
  t "right password while blocked" "30" (fun () -> login t0 "good");
  t "attempts don't extend it" "10" (fun () -> login (t0 + 20) "wrong");
  t "other user, same IP" "ok" (fun () -> login ~user:"test_b" t0 "good");
  t "same user, other IP" "ok" (fun () -> login ~ip:other_ip t0 "good");
  t "the delay doubles" "60" (fun () -> login (t0 + 30) "wrong");
  t "clock set back" "60" (fun () -> login (t0 - 5000) "good");
  t "again" "120" (fun () -> login (t0 + 90) "wrong");
  t "accepted after the delay" "ok" (fun () -> login (t0 + 210) "good");
  t "counter back to 0" "bad" (fun () -> login (t0 + 210) "wrong");
  t "forgotten after a while" "bad bad bad bad 30" (fun () -> bad (t0 + 5000) 5);
  t "up to the maximum" "60 120 240 480 600 600" (fun () ->
    let now = ref (t0 + 5030) in
    String.concat " " (List.map (fun d ->
      let r = login !now "wrong" in now := !now + d; r) [60; 120; 240; 480; 600; 600]));
  t "lower maximum while blocked" "100 ok" (fun () ->
    let max_delay = Options.(!!) CommonOptions.login_max_delay in
    Options.(=:=) CommonOptions.login_max_delay 100;
    let now = t0 + 5030 + 60 + 120 + 240 + 480 + 600 in
    let a = login now "good" in
    Options.(=:=) CommonOptions.login_max_delay 0;
    let b = login now "good" in
    Options.(=:=) CommonOptions.login_max_delay max_delay;
    a ^ " " ^ b);
  t "unknown users share few entries" "true" (fun () ->
    for i = 1 to 600 do
      ignore (login ~user:(sprintf "nobody%d" i) (t0 + 9000) "x")
    done;
    string_of_bool (Hashtbl.length U.login_failures <= 300))

let test_password_hash () =
  let module P = PasswordHash in
  let module U = CommonUserDb in
  let open CommonTypes in
  let t s expected f =
    test ~s:("password: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %s, expected %s" r expected)) in
  let hash pass salt n () = P.to_hex (P.pbkdf2_sha256 pass salt n) in
  t "1 iteration" "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"
    (hash "password" "salt" 1);
  t "2 iterations" "ae4d0c95af6b46d32d0adff928f06dd02a303f8ef3c251dfd6e2d85a95474c43"
    (hash "password" "salt" 2);
  t "4096 iterations" "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a"
    (hash "password" "salt" 4096);
  t "create and check" "true false false true" (fun () ->
    let h = P.create ~iterations:10 "secret" in
    sprintf "%b %b %b %b" (P.check "secret" h) (P.check "Secret" h) (P.check "" h)
      (h <> P.create ~iterations:10 "secret"));
  t "not valid" "false false false false false" (fun () ->
    let h = String.make 64 'a' in
    String.concat " " (List.map (fun s -> string_of_bool (P.is_valid s))
      [""; "x"; "pbkdf2-sha256$0$aa$" ^ h; "pbkdf2-sha256$99999999999$aa$" ^ h;
        "pbkdf2-sha256$10$aa$aa"]));
  let md4 = Md4.Md4.string "secret" in
  let kind user = match (U.user2_user_find user).user_pass with
    | Md4_password m when m = md4 -> "md4"
    | Md4_password m when m = U.no_md4 -> "none"
    | Md4_password _ -> if U.has_empty_password (U.user2_user_find user) then "empty" else "other"
    | Hashed_password _ -> "hash" in
  let ip = Ip.of_string "192.0.2.3" in
  let login pass = match U.check_login ip "hash_a" pass with
    | U.Login_accepted -> "ok" | _ -> "bad" in
  t "new hash at the first good login" "md4 bad md4 ok hash ok bad" (fun () ->
    U.user2_user_add "hash_a" (Md4_password md4) ();
    let session = U.user_session "hash_a" in
    let a = kind "hash_a" in let b = login "wrong" in let c = kind "hash_a" in
    let d = login "secret" in let e = kind "hash_a" in
    let f = login "secret" in let g = login "wrong" in
    assert (session = U.user_session "hash_a");
    String.concat " " [a; b; c; d; e; f; g]);
  t "another password" "bad ok" (fun () ->
    U.user2_user_set_password (U.user2_user_find "hash_a") "other";
    let a = login "secret" in a ^ " " ^ login "other");
  t "empty password" "empty true ok empty" (fun () ->
    let user = U.user2_user_find "hash_a" in
    U.user2_user_set_password user "";
    let a = kind "hash_a" in let b = U.has_empty_password user in
    let c = login "" in
    sprintf "%s %b %s %s" a b c (kind "hash_a"));
(* as in users.ini *)
  let load fields =
    let user = U.UserOption.value_to_user (Options.Module (List.map (fun (n, v) ->
      n, Options.string_to_value v) (("user_name", "hash_b") :: fields))) in
    U.update_user "hash_b" (Some user);
    kind "hash_b" in
  let hash = P.create ~iterations:10 "secret" and md4 = Md4.Md4.to_string md4 in
  let zeros = String.make 32 '0' in
  t "users.ini" "md4 md4 hash hash md4 empty none none none" (fun () ->
    String.concat " " (List.map load [
      ["user_pass", md4];
      ["user_pass", md4; "user_hash", ""];
      ["user_pass", zeros; "user_hash", hash];
      ["user_hash", hash];
      ["user_pass", md4; "user_hash", hash];
      [];
      ["user_pass", zeros];
      ["user_pass", zeros; "user_hash", "x"];
      ["user_hash", "x"]]));
  t "saved" "hash true true" (fun () ->
    ignore (load ["user_hash", hash]);
    match U.UserOption.user_to_value (U.user2_user_find "hash_b") with
    | Options.Module l ->
        let get n = Options.value_to_string (List.assoc n l) in
        let same = get "user_hash" = hash in
        sprintf "%s %b %b" (load ["user_pass", get "user_pass"; "user_hash", get "user_hash"])
          (get "user_pass" = zeros) same
    | _ -> "?");
  List.iter U.user2_user_remove ["hash_a"; "hash_b"]

let test_bad_password_message () =
  let encode version seconds =
    let b = Buffer.create 10 in
    GuiEncoding.to_gui (Array.make (GuiProto.to_gui_last_opcode + 1) version) b
      (GuiProto.BadPassword seconds);
    Buffer.contents b in
  test ~s:"BadPassword for old GUIs" (fun () -> assert (encode 41 30 = "\047\000"));
  test ~s:"BadPassword with seconds" (fun () -> assert (encode 42 30 = "\047\000\030\000\000\000"))

let test_gui_decimals () =
  let t f expected =
    test ~s:("decimals for the GUIs: " ^ expected) (fun () ->
      let r = GuiEncoding.string_of_decimal f in
      if r <> expected then failwith r) in
  t 0. "0.00"; t 12.05 "12.05"; t 12.5 "12.50"; t 0.29 "0.29"; t 25. "25.00";
  t 7.999 "7.99"; t (-0.5) "-0.50"; t 1234567.01 "1234567.01"

let test_permissions () =
  let open CommonTypes in
  let open CommonFile in
  let module U = CommonUserDb in
  let module C = CommonComplexOptions in
  let (!!) = Options.(!!) and (=:=) = Options.(=:=) in
  U.user2_group_add "perm_g" false;
  let add name default_group =
    U.user2_user_add name (CommonTypes.Md4_password (Md4.Md4.string "x")) ~groups:["perm_g"] ~default_group () in
  add "perm_owner" (Some "perm_g");
  add "perm_member" (Some "perm_g");
  U.user2_user_add "perm_other" (CommonTypes.Md4_password (Md4.Md4.string "x")) ~groups:[] ~default_group:None ();
  let run_as ?(output = TEXT) ui_user args =
    let o = { conn_output = output; conn_sortvd = NotSorted; conn_filter = (fun _ -> ());
      conn_buf = Buffer.create 100; conn_user = ui_user;
      conn_width = 80; conn_height = 0; conn_info = None } in
    (try
      DriverCommands.execute_command !CommonNetwork.network_commands o
        (List.hd args) (List.tl args)
    with e -> Buffer.add_string o.conn_buf (Printexc2.to_string e));
    Buffer.contents o.conn_buf in
  let run user args = run_as (U.find_ui_user user) args in
  let refused s = String2.contains s "You are not allowed" in
  let t s expected f =
    test ~s:("permissions: " ^ s) (fun () ->
      let r = f () in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let commands = List.map (fun (name, _, _, _) -> name) !CommonNetwork.network_commands in
  List.iter (fun cmd ->
    t (cmd ^ " exists") "true" (fun () -> string_of_bool (List.mem cmd commands));
    t (cmd ^ " is for admins") "true" (fun () ->
      string_of_bool (refused (run "perm_owner" [cmd; "x"]))))
    DriverCommands.admin_only_commands;
  t "admins can use them" "false" (fun () -> string_of_bool (refused (run "admin" ["options"])));
(* a download of perm_owner, that the users of perm_g can see *)
  let ops = new_file_ops DcGlobals.network in
  let calls = ref [] in
  let called name _ = calls := name :: !calls in
  ops.op_file_check <- called "check";
  ops.op_file_debug <- (fun _ -> "debug info");
(* enough to know that it is printed *)
  ops.op_file_info <- (fun _ -> failwith "the file");
  let impl = { (dummy_file_impl ()) with
    impl_file_ops = ops;
    impl_file_best_name = "name";
    impl_file_owner = U.user2_user_find "perm_owner";
    impl_file_group = Some (U.user2_group_find "perm_g") } in
  update_file_num impl;
  let file = as_file impl in
  let num = string_of_int impl.impl_file_num in
  let old_files = !!C.files in
  C.files =:= file :: old_files;
  let all_users f =
    String.concat " " (List.map f ["perm_other"; "perm_member"; "perm_owner"; "admin"]) in
  let count name user args =
    calls := [];
    ignore (run user args);
    string_of_int (List.length (List.filter ((=) name) !calls)) in
  t "rename" "name name perm_owner admin" (fun () -> all_users (fun user ->
    ignore (run user ["rename"; num; user]);
    file_best_name file));
  t "rename says why" "true" (fun () ->
    string_of_bool (refused (run "perm_other" ["rename"; num; "x"])));
  t "priority" "0 0 5 5" (fun () -> all_users (fun user ->
    ignore (run user ["priority"; "=5"; num]);
    let p = file_priority file in
    set_file_priority file 0;
    string_of_int p));
  t "verify_chunks" "0 0 1 1" (fun () ->
    all_users (fun user -> count "check" user ["verify_chunks"; num]));
  t "verify_chunks all" "0 0 1 1" (fun () ->
    all_users (fun user -> count "check" user ["verify_chunks"; "all"]));
  List.iter (fun args ->
    let name = String.concat " " args in
    t (name ^ " says why") "true true false false" (fun () -> all_users (fun user ->
      let r = run user args in
      ignore (run user ["confirm"; "no"]);
      set_file_priority file 0;
      string_of_bool (refused r && not (String2.contains r "done")))))
    [["priority"; "5"; num]; ["pause"; num]; ["resume"; num]; ["cancel"; num];
     ["verify_chunks"; num]];
  t "pause" "false false true true" (fun () -> all_users (fun user ->
    impl.impl_file_state <- FileDownloading;
    ignore (run user ["pause"; num]);
    let paused = file_state file = FilePaused in
    impl.impl_file_state <- FileNew;
    string_of_bool paused));
  t "all is only for own downloads" "false false false false" (fun () ->
    all_users (fun user -> string_of_bool (refused (run user ["priority"; "0"; "all"]))));
(* only for the users that can see the download *)
  impl.impl_file_best_name <- "name";
  t "name of the download" "false true" (fun () -> String.concat " " (List.map (fun user ->
    string_of_bool (String2.contains (run user ["pause"; num]) (sprintf "download %s (name)" num)))
    ["perm_other"; "perm_member"]));
  t "name with control characters" (sprintf "You are not allowed to change download %s (a__b_[1mc__d\195\169)\n" num)
    (fun () ->
      impl.impl_file_best_name <- "a\r\nb\027[1mc\194\155d\195\169";
      let r = run "perm_member" ["pause"; num] in
      impl.impl_file_best_name <- "name";
      r);
  t "name with HTML" "true false" (fun () ->
    impl.impl_file_best_name <- "<b>\\<script\\>";
    let r = Http_server.html_escaped
      (run_as ~output:HTML (U.find_ui_user "perm_member") ["pause"; num]) in
    impl.impl_file_best_name <- "name";
    sprintf "%b %b" (String2.contains r "script") (String2.contains r "<script" || String2.contains r "<b>"));
(* GUIs recognize the refusals by the start of the text, or by the message of
   protocol 43: they can't change *)
  let n = impl.impl_file_num in
  let module P = GuiProto in
  let answers ?version user message =
    String.concat "|" (List.map (function
      | P.Console s -> sprintf "%S" s
      | P.Request_refused r ->
          sprintf "%d %s %d [%s] %S" r.P.refused_opcode (match r.P.refused_reason with
            | P.Refused_other -> "other"
            | P.Refused_no_permission -> "permission"
            | P.Refused_option_fixed -> "fixed"
            | P.Refused_option_value -> "value")
            r.P.refused_num r.P.refused_option r.P.refused_text
      | m -> P.string_of_to_gui m)
      (DriverInterface.answers ?version (U.find_ui_user user) message)) in
  let gui user message opcode reason num option before text =
    let name = sprintf "GUI %s: %s %d %s" user (P.string_of_from_gui message) num option in
    let console = sprintf "%S" (before ^ text ^ "\n") in
    t (name ^ " (42)") console (fun () -> answers ~version:42 user message);
    t name (sprintf "%s|%d %s %d [%s] %S" console opcode reason num option text)
      (fun () -> answers user message) in
  gui "perm_member" (P.SwitchDownload (n, false)) 23 "permission" n "" "\n"
    (sprintf "You are not allowed to change download %d (name)" n);
  let not_allowed (opcode, message, num, option, what) =
    gui "perm_other" message opcode "permission" num option "\n"
      ("You are not allowed to " ^ what) in
(* a download that doesn't exist has the same answer *)
  List.iter (fun n ->
    List.iter (fun (opcode, message) ->
      not_allowed (opcode, message, n, "", sprintf "change download %d" n))
      [23, P.SwitchDownload (n, false); 23, P.SwitchDownload (n, true);
       11, P.RemoveDownload_query n; 51, P.SetFilePriority (n, 1);
       24, P.VerifyAllChunks n; 20, P.ConnectAll n; 56, P.RenameFile (n, "x");
       13, P.SaveFile (n, "x")];
    List.iter (fun (opcode, message) ->
      not_allowed (opcode, message, n, "", sprintf "see download %d" n))
      [30, P.Preview n; 37, P.GetFile_info n; 34, P.GetFile_locations n;
       25, P.QueryFormat n]) [n; 987654];
  List.iter not_allowed
    [28, P.SetOption ("max_opened_connections", "1"), -1, "max_opened_connections", "change options";
     10, P.SaveOptions_query ["max_opened_connections", "1"], -1, "max_opened_connections", "change options";
     10, P.SaveOptions_query ["max_opened_connections", "1"; "x", "1"], -1, "", "change options";
     40, P.EnableNetwork (1, false), 1, "", "enable or disable networks";
     62, P.DisconnectClient 1, 1, "", "disconnect clients";
     3, P.KillServer, -1, "", "kill MLDonkey";
     2, P.CleanOldServers, -1, "", "remove servers";
     9, P.RemoveServer_query 1, 1, "", "remove servers";
     22, P.DisconnectServer 1, 1, "", "disconnect servers";
     54, P.AddServer_query (1, Ip.of_string "192.0.2.1", 4661), 1, "", "add servers";
     14, P.AddClientFriend 1, 1, "", "add friends";
     15, P.AddUserFriend 1, 1, "", "add friends";
     16, P.RemoveFriend 1, 1, "", "remove friends";
     17, P.RemoveAllFriends, -1, "", "remove friends";
     66, P.ServerRename (1, "x"), 1, "", "rename servers";
     67, P.ServerSetPreferred (1, true), 1, "", "change preferred status"];
  let failed opcode message reason num option text =
    gui "admin" message opcode reason num option "Failure: " text in
  let fixed = "option allow_shell_urls can only be changed in downloads.ini, while the core is not running" in
  let invalid name = sprintf "Invalid value for option %s" name in
  failed 23 (P.SwitchDownload (987654, false)) "other" 987654 "" "There is no download 987654";
  failed 28 (P.SetOption ("allow_shell_urls", "true")) "fixed" (-1) "allow_shell_urls" fixed;
  failed 28 (P.SetOption ("max_opened_connections", "x")) "value" (-1) "max_opened_connections"
    (invalid "max_opened_connections");
  failed 28 (P.SetOption ("BT-max_uploaders_per_torrent", "x")) "value" (-1)
    "BT-max_uploaders_per_torrent" (invalid "BT-max_uploaders_per_torrent");
  failed 28 (P.SetOption ("no_option", "x")) "other" (-1) "no_option" "There is no option no_option";
  let max_downloads () = !!CommonOptions.max_concurrent_downloads in
  let old_max = max_downloads () in
  failed 10 (P.SaveOptions_query ["allow_shell_urls", "true"; "max_concurrent_downloads", "77"])
    "fixed" (-1) "allow_shell_urls" fixed;
  t "GUI: the other options are set" "77" (fun () -> string_of_int (max_downloads ()));
  CommonOptions.max_concurrent_downloads =:= old_max;
  failed 10 (P.SaveOptions_query ["allow_shell_urls", "true"; "no_option", "1"])
    "other" (-1) "" (fixed ^ "\nThere is no option no_option");
  t "GUI: no message for a command" "false" (fun () ->
    string_of_bool (String2.contains
      (answers "perm_other" (P.Command ("priority 1 " ^ num))) "permission"));
  t "GUI: nothing for the lists of uploads" "" (fun () ->
    String.concat "" (List.map (answers "perm_other")
      [P.RefreshUploadStats; P.GetUploaders; P.GetPending]));
  t "GUI: message 60" "3c00 1c00 0300 ffffffff 0200 6162 0300 786363" (fun () ->
    let buf = Buffer.create 100 in
    GuiEncoding.to_gui (Array.make 61 43) buf (P.Request_refused {
      P.refused_opcode = 28; refused_reason = P.Refused_option_value; refused_num = -1;
      refused_option = "ab"; refused_text = "xcc" });
    let s = Buffer.contents buf in
    let hex pos len = String.concat "" (Array.to_list (Array.init len (fun i ->
      sprintf "%02x" (Char.code s.[pos+i])))) in
    String.concat " " [hex 0 2; hex 2 2; hex 4 2; hex 6 4; hex 10 2; hex 12 2; hex 14 2;
      hex 16 (String.length s - 16)]);
  t "vd says why" "true false false false" (fun () -> all_users (fun user ->
    string_of_bool (refused (run user ["vd"; num]))));
  t "preview" "true" (fun () ->
    string_of_bool (refused (run "perm_other" ["preview"; num])));
  t "debug_file" "false true true true" (fun () -> all_users (fun user ->
    string_of_bool (String2.contains (run user ["debug_file"; num]) "debug info")));
  t "merge" "true true" (fun () -> String.concat " " (List.map (fun user ->
    string_of_bool (refused (run user ["merge"; num; num]))) ["perm_other"; "perm_member"]));
  t "set_subfile_prio" "true true" (fun () -> String.concat " " (List.map (fun user ->
    string_of_bool (refused (run user ["set_subfile_prio"; num; "0"; "0"])))
    ["perm_other"; "perm_member"]));
  t "cancel" "false false true true" (fun () -> all_users (fun user ->
    let r = String2.contains (run user ["cancel"; num]) "the file" in
    ignore (run user ["confirm"; "no"]);
    string_of_bool r));
  t "cancel of another user" "false true" (fun () ->
    ignore (run "perm_owner" ["cancel"; num]);
    let shown user = string_of_bool (String2.contains (run user ["confirm"; "what"]) "the file") in
    let other = shown "admin" in
    ignore (run "perm_other" ["confirm"; "no"]);
    let own = shown "perm_owner" in
    ignore (run "perm_owner" ["confirm"; "no"]);
    other ^ " " ^ own);
  C.files =:= old_files;
  let old_done = !!C.done_files in
  C.done_files =:= file :: old_done;
  t "vd of a finished file" "false true true true" (fun () -> all_users (fun user ->
    string_of_bool (String2.contains (run user ["vd"; num]) "the file")));
  let old_state = impl.impl_file_state in
  impl.impl_file_state <- FileDownloaded;
  ops.op_file_files <- (fun _ _ -> [file]);
  let cancel user num =
    let r = run user ["cancel"; num] in
    ignore (run user ["confirm"; "no"]);
    if String2.contains r "the file" then "yes" else r in
  t "cancel of a finished download" "false false yes yes" (fun () -> all_users (fun user ->
    let r = cancel user num in
    if refused r then "false" else r));
  t "cancel all: not the finished ones" "No downloads to cancel" (fun () -> cancel "admin" "all");
  t "cancel of nothing" "There is no download 987654\nNo downloads to cancel" (fun () ->
    cancel "admin" "987654");
  C.done_files =:= old_done;
  impl.impl_file_state <- FileShared;
  let gone = sprintf "There is no download %d\nNo downloads to cancel" n in
  let incoming = sprintf "Download %d is already in the incoming directory\nNo downloads to cancel" n in
  t "cancel of a file of incoming" (String.concat " " [gone; incoming; incoming; incoming]) (fun () ->
    all_users (fun user -> cancel user num));
(* it can go there between the command and the confirmation *)
  let cancelled = ref 0 in
  ops.op_file_cancel <- (fun _ -> incr cancelled);
  t "confirm: not a file of incoming, a finished download yes" "0 1 false" (fun () ->
    CommonInteractive.file_cancel file (U.admin_user ());
    let a = !cancelled in
    impl.impl_file_state <- FileDownloaded;
    C.done_files =:= file :: old_done;
    CommonInteractive.file_cancel file (U.admin_user ());
    sprintf "%d %d %b" a !cancelled (List.memq file !!C.done_files));
  impl.impl_file_state <- FileDownloaded;
  C.done_files =:= file :: old_done;
  let failure = sprintf "Failure: could not commit download %d (name): " n in
  t "commit that fails" "nothing nothing true true" (fun () -> all_users (fun user ->
    let r = run user ["commit"] in
    if r = "No downloads to commit\n" then "nothing"
    else string_of_bool (String2.starts_with r failure && not (String2.contains r "Committed"))));
  t "SaveFile that fails" "false false true true" (fun () -> all_users (fun user ->
    string_of_bool (List.exists (function
      | P.Console s -> String2.starts_with s failure
      | _ -> false)
      (DriverInterface.answers (U.find_ui_user user) (P.SaveFile (n, "name"))))));
  t "commit that fails: log of each new reason" "1 1 2" (fun () ->
    Hashtbl.reset CommonInteractive.commit_errors;
    count_log_lines (fun lines ->
      let a = ignore (CommonInteractive.file_try_commit file); lines () in
      let b = ignore (CommonInteractive.file_try_commit file); lines () in
      Hashtbl.replace CommonInteractive.commit_errors n "another reason";
      let c = ignore (CommonInteractive.file_try_commit file); lines () in
      sprintf "%d %d %d" a b c));
  t "commit that nobody asked for: one message" "0 1 1" (fun () ->
    let count () = List.length (List.filter (function
      | File_commit_error_event _ -> true | _ -> false) !CommonEvent.events_list) in
    CommonEvent.events_list := [];
    CommonInteractive.file_commit file;
    let a = count () in
    Hashtbl.reset CommonInteractive.commit_errors;
    CommonInteractive.file_commit file;
    let b = count () in
    CommonInteractive.file_commit file;
    let c = count () in
    CommonEvent.events_list := [];
    sprintf "%d %d %d" a b c);
  impl.impl_file_state <- old_state;
  C.done_files =:= old_done;
  t "page of the users" "false true" (fun () ->
    let user = U.user2_user_find "perm_owner" in
    U.user2_user_set_mail user "\\<b\\>\"";
    let r = Http_server.html_escaped (run_as ~output:HTML (U.find_ui_user "admin") ["users"]) in
    U.user2_user_set_mail user "";
    sprintf "%b %b" (String2.contains r "<b>") (String2.contains r "&lt;b"));
  t "log without passwords" "useradd (hidden)|set smtp_login x|set (hidden)|vd 1" (fun () ->
    String.concat "|" (List.map DriverCommands.line_for_log
      ["useradd a secret"; "set smtp_login x"; "set smtp_password secret"; "vd 1"]));
  t "console without passwords" "passwd (hidden)|useradd (hidden)|auth (hidden)|set (hidden)|rename 1 \"a  b\"|" (fun () ->
    String.concat "|" (List.map DriverCommands.line_for_console
      ["passwd secret"; "useradd a secret"; "auth a secret"; "set smtp_password secret"; "rename 1 \"a  b\""; ""]));
  t "absolute commit directory" "incoming/files/tmp/x" (fun () ->
    Filename2.normalize (Filename.concat "incoming/files" "/tmp/x"));
  t "names without upper case" "true true true true true false false false false" (fun () ->
    String.concat " " (List.map (fun (a, b) -> string_of_bool (U.same_name a b))
      ["User", "uSER"; "\xC3\x89va \xC3\x91", "\xC3\xA9VA \xC3\xB1"; "\xC5\x81", "\xC5\x82";
       "\xD0\x96\xCE\xA9", "\xD0\xB6\xCF\x89"; "\xC5\xBD", "\xC5\xBE";
       "user", "user1"; "\xC3\x97", "\xC3\xB7"; "e", "\xC3\xA9"; "\xC3\xA9", "\xC3\xA8"]));
  t "release: no name of the others" "false" (fun () ->
    string_of_bool (String2.contains (run "perm_other" ["release"; num]) "name"));
  t "session of a removed user" "true false" (fun () ->
    U.user2_user_add "perm_gone" (CommonTypes.Md4_password (Md4.Md4.string "x")) ~groups:[] ~default_group:None ();
    let gone = U.find_ui_user "perm_gone" in
    let session = U.user_session "perm_gone" in
    let there () = string_of_bool (U.refresh_ui_user session gone <> None) in
    let a = there () in
    U.user2_user_remove "perm_gone";
    a ^ " " ^ there ());
  t "session after a new password" "true false true false" (fun () ->
    let add () = U.user2_user_add "perm_gone" (CommonTypes.Md4_password (Md4.Md4.string "x")) ~groups:[] ~default_group:None () in
    add ();
    let gone = U.find_ui_user "perm_gone" in
    let there session = string_of_bool (U.refresh_ui_user session gone <> None) in
    let first = U.user_session "perm_gone" in
    let a = there first in
    ignore (run "perm_gone" ["passwd"; "y"]);
    let second = U.user_session "perm_gone" in
    let b = there first and c = there second in
    (* another user with the same name *)
    U.user2_user_remove "perm_gone";
    add ();
    let d = there second in
    U.user2_user_remove "perm_gone";
    String.concat " " [a; b; c; d]);
  t "usercommit" ", a/b, a/b" (fun () ->
    let set user = ignore (run user ["usercommit"; "perm_owner"; if user = "admin" then "a/b" else "c"]);
      U.user2_user_commit_dir "perm_owner" in
    let a = set "perm_owner" in
    let b = set "admin" in
    let c = set "perm_owner" in
    String.concat ", " [a; b; c]);
  t "usercommit of another user" "" (fun () ->
    ignore (run "perm_owner" ["usercommit"; "perm_other"; "a"]);
    U.user2_user_commit_dir "perm_other");
  t "useradd of a removed user" "false" (fun () ->
    U.user2_user_add "perm_gone" (CommonTypes.Md4_password (Md4.Md4.string "x")) ~groups:[] ~default_group:None ();
    let gone = U.find_ui_user "perm_gone" in
    U.user2_user_remove "perm_gone";
    ignore (run_as gone ["useradd"; "perm_gone"; "x"]);
    string_of_bool (U.user2_user_exists "perm_gone"));
  t "useradd" "false false true" (fun () ->
    String.concat " " (List.map (fun group ->
      ignore (run "admin" ("useradd" :: "perm_new" :: "x" :: group));
      let admin = U.user2_is_admin (U.user2_user_find "perm_new") in
      U.user2_user_remove "perm_new";
      string_of_bool admin) [[]; ["none"]; ["mldonkey"]]));
  t "usermail" "a@example.com a@example.com" (fun () ->
    String.concat " " (List.map (fun mail ->
      ignore (run "perm_owner" ["usermail"; "perm_owner"; mail]);
      (U.user2_user_find "perm_owner").user_mail)
      ["a@example.com"; "b@example.com\r\nRCPT TO:<c@example.com>"]));
  t "torrent from a local file" "true" (fun () ->
    let name = Filename.temp_file "mldonkey_test" ".torrent" in
    let r = run "perm_other" ["dllink"; name] in
    Sys.remove name;
    string_of_bool (String2.contains r "not allowed"));
  t "server links" "true" (fun () ->
    string_of_bool (String2.contains
      (run "perm_other" ["dllink"; "ed2k://|server|192.0.2.1|4661|/"]) "not allowed"))

let write_file name s =
  Unix2.tryopen_write_bin name (fun oc -> output_string oc s)

let test_archives () =
  let t s expected f =
    test ~s (fun () ->
      let r = try f () with e -> "exception " ^ Printexc2.to_string e in
      if r <> expected then failwith (Printf.sprintf "%S" r)) in
  let with_temp ext f =
    let name = Filename.temp_file "mldonkey_test" ext in
    let r = try f name with e -> Sys.remove name; raise e in
    Sys.remove name; r in
  let make_zip name entries =
    Unix2.tryopen_write_zip name (fun oc ->
      List.iter (fun (file, level, s) -> Zip.add_entry ~level s oc file) entries) in
  let list = "192.0.2.0 - 192.0.2.255 , 000 , test\n" in
  let ranges name = string_of_int (Ip_set.bl_length (Ip_set.load name)) in
  let is_error f = try f () with _ -> "error" in
  t "zip outside of the directory" "1 false" (fun () -> with_temp ".zip" (fun name ->
    let other = "../mldonkey_test_zip.txt" in
    make_zip name [(other, 6, list)];
    let n = ranges name in
    let r = Printf.sprintf "%s %b" n (Sys.file_exists other) in
    (try Sys.remove other with _ -> ());
    r));
  t "zip with several files" "1" (fun () -> with_temp ".zip" (fun name ->
    make_zip name [("readme", 6, "nothing\n"); ("list", 0, list)];
    ranges name));
  t "zip entry over the limit" "error" (fun () -> with_temp ".zip" (fun name ->
    make_zip name [("a", 6, String.make 5000 'a')];
    Unix2.tryopen_read_zip name (fun ic -> is_error (fun () ->
      Misc.zip_extract_entry ~max_size:4999 ic (Zip.find_entry ic "a")))));
  t "zip with a false size" "error error" (fun () ->
    String.concat " " (List.map (fun level -> with_temp ".zip" (fun name ->
      make_zip name [("a", level, String.make 5000 'a')];
      Unix2.tryopen_read_zip name (fun ic ->
        let e = Zip.find_entry ic "a" in
        let e = if level = 0
          then { e with Zip.uncompressed_size = 50000; compressed_size = 50000 }
          else { e with Zip.uncompressed_size = 10 } in
        is_error (fun () -> Misc.zip_extract_entry ic e)))) [0; 6]));
  t "gz" "10000 error" (fun () -> with_temp ".gz" (fun name ->
    Unix2.tryopen_write_gzip name (fun oc ->
      Gzip.output oc (Bytes.make 10000 'a') 0 10000);
    let file = Misc.gz_extract name in
    let size = Unix32.getsize file in
    Sys.remove file;
    Printf.sprintf "%Ld %s" size
      (is_error (fun () -> Misc.gz_extract ~max_size:9999 name))));
  t "truncated deflate" "error" (fun () ->
    let b = Buffer.create 100 in
    Zlib.compress ~header:false (let first = ref true in fun buf ->
        if !first then (first := false;
          for i = 0 to 999 do Bytes.set buf i (Char.chr (Random.int 256)) done; 1000)
        else 0)
      (fun buf len -> Buffer.add_string b (Bytes.sub_string buf 0 len));
    let s = String.sub (Buffer.contents b) 0 500 in
    is_error (fun () ->
      Zlib.uncompress ~header:false (let first = ref true in fun buf ->
          if !first then (first := false; Bytes.blit_string s 0 buf 0 500; 500) else 0)
        (fun _ _ -> ());
      "ok"));
  t "blocklist that can't be loaded" "1 1 0" (fun () -> with_temp ".txt" (fun name ->
    let module B = CommonBlocking in
    let load name =
      B.set_ip_blocking_list name;
      string_of_int (Ip_set.bl_length !B.ip_blocking_list) in
    write_file name list;
    let a = load name in
    write_file name "<html>error</html>\n";
    let b = load name in
    a ^ " " ^ b ^ " " ^ load ""))

let test_xml () =
  let t s expected xml =
    test ~s (fun () ->
      let r = try Xml.to_string (Xml.parse_string xml)
        with Failure _ -> "failure" in
      if r <> expected then failwith (Printf.sprintf "%S" r)) in
  t "XML text" "<a>b&#x0A;c<d/>e</a>" "<a>b<!-- x -->c<d/>e</a>";
  let nested n = String.concat "" (Array.to_list (Array.make n "<a>")
    @ Array.to_list (Array.make n "</a>")) in
  t "XML too deep" "failure" (nested 5000);
  test ~s:"XML depth" (fun () -> ignore (Xml.parse_string (nested 500)))

let test_http_request () =
  let module H = Http_client in
  let t s expected url =
    test ~s (fun () ->
      let r = try H.make_full_request { H.basic_request with H.req_url = Url.of_string url }
        with Failure _ -> "failure" in
      let first = match String2.split r '\r' with l :: _ -> l | [] -> "" in
      let hosts = List.filter (fun l -> String2.starts_with l "\nHost:") (String2.split r '\r') in
      let r = Printf.sprintf "%s|%d" first (List.length hosts) in
      if r <> expected then failwith (Printf.sprintf "%S" r)) in
  t "request" "GET /a%20b?c=d HTTP/1.0|1" "http://example.com/a b?c=d";
  t "request with CR LF" "GET /a%0D%0AHost:%20x HTTP/1.0|1" "http://example.com/a\r\nHost: x";
  t "host with CR LF" "failure|0" "http://example.com\r\nX/a"

(* https has its own port, and the address of a user can be in upper case *)
let test_https_urls () =
  List.iter (fun (text, port, shown) ->
      let url = Url.of_string text in
      if url.Url.proto <> "https" || url.Url.port <> port || Url.to_string url <> shown
        || Url.to_string_no_args url <> shown then begin
          pr "Test https url failed: %s is %s, %d" text (Url.to_string url) url.Url.port;
          incr failures
        end)
    [ "https://example.org/a", 443, "https://example.org/a";
      "HTTPS://example.org:443/a", 443, "https://example.org/a";
      "https://example.org:80/a", 80, "https://example.org:80/a";
      "https://192.0.2.1:8443/a", 8443, "https://192.0.2.1:8443/a" ]

(* the address of a redirection, that can be only a part of it *)
let test_location_url () =
  List.iter (fun (old, location, expected) ->
      let result = try Url.to_string (Http_client.location_url (Url.of_string old) location)
        with Failure _ -> "failure" in
      if result <> expected then begin
          pr "Test location failed: %S from %s is %s and not %s" location old result expected;
          incr failures
        end)
    [ "http://a.org/b/c?d", "https://x.org/y", "https://x.org/y";
      "http://a.org/b/c?d", "HTTP://x.org:80/y#z", "http://x.org/y";
      "https://a.org:8443/b/c?d", "//x.org/y", "https://x.org/y";
      "https://a.org:8443/b/c?d", "/y?http://z", "https://a.org:8443/y?http://z";
      "http://a.org/b/c?d=/e/", "y", "http://a.org/b/y";
      "http://a.org/b/c", "./y", "http://a.org/b/y";
      "http://a.org/b/c/d", "../../y", "http://a.org/y";
      "http://a.org/b", "../../y", "http://a.org/y";
      "http://a.org/b/c?d", "?y", "http://a.org/b/c?y";
      "http://a.org/b", "", "failure";
      "http://a.org/b", "http:///y", "failure";
      (* the password: only for the same server, and not without encryption *)
      "http://u:p@a.org/b", "/y", "http://u:p@a.org/y";
      "http://u:p@a.org/b", "https://a.org/y", "https://u:p@a.org/y";
      "http://u:p@a.org/b", "http://v:q@a.org/y", "http://v:q@a.org/y";
      "http://u:p@a.org/b", "http://x.org/y", "http://x.org/y";
      "http://u:p@a.org/b", "http://a.org:81/y", "http://a.org:81/y";
      "https://u:p@a.org/b", "http://a.org/y", "http://a.org/y" ]

let test_directory_error () =
  test ~s:"directory error: text and log" (fun () ->
    let name = Filename.temp_file "mldonkey_test" "" in
    Unix2.exit_on_directory_error := false;
    let error ?log () =
      try Unix2.can_write_to_directory ?log (Filename.concat name "a"); "ok" with Failure s -> s in
    let r = count_log_lines (fun lines ->
      let a = error ~log:false () in
      let n = lines () in
      let b = error () in
      sprintf "%b %b %d %d" (a = b) (a <> "ok") n (lines ())) in
    Unix2.exit_on_directory_error := true;
    Sys.remove name;
    if r <> "true true 0 1" then failwith r);
  test ~s:"directory error" (fun () ->
    let name = Filename.temp_file "mldonkey_test" "" in
    Unix2.exit_on_directory_error := false;
    let r = try Unix2.safe_mkdir (Filename.concat name "a"); "ok" with _ -> "exception" in
    Unix2.exit_on_directory_error := true;
    Sys.remove name;
    if r <> "exception" then failwith r)

let test_give_root_file () =
  if not Autoconf.windows && Unix.geteuid () = 0 then begin
    let module L = Unix.LargeFile in
    let dir = Filename.temp_file "mldonkey_test" "" in
    Sys.remove dir;
    Unix2.safe_mkdir dir;
    let path = Filename.concat dir in
    let t s expected name = test ~s:("give a file of root: " ^ s) (fun () ->
      Unix2.give_root_file (path name) 12345 12346;
      let r = L.stat (path name) in
      let r = sprintf "%d:%d" r.L.st_uid r.L.st_gid in
      if r <> expected then failwith r) in
    let file name =
      let fd = Unix.openfile (path name) [Unix.O_WRONLY; Unix.O_CREAT] 0o600 in
      Unix.close fd in
    file "file"; file "secret"; file "secret2"; file "other";
    Unix.mkdir (path "dir") 0o755;
    Unix.mkdir (path "secret_dir") 0o755;
    Unix.symlink "secret" (path "link");
    Unix.symlink "secret_dir" (path "link_dir");
    Unix.link (path "secret2") (path "hard_link");
    Unix.chown (path "other") 12347 0;
    t "file" "12345:12346" "file";
    t "directory" "12345:12346" "dir";
    t "link" "0:0" "link";
    t "link to a directory" "0:0" "link_dir";
    t "hard link" "0:0" "hard_link";
    t "file of another user" "12347:0" "other";
    test ~s:"directories made in this run" (fun () -> assert (List.mem dir !Unix2.created_directories));
    List.iter (fun f -> Sys.remove (path f))
      ["file"; "secret"; "secret2"; "other"; "link"; "link_dir"; "hard_link"];
    List.iter (fun f -> Unix.rmdir (path f)) ["dir"; "secret_dir"];
    Unix.rmdir dir
  end

let test_web_kinds () =
  let (!!) = Options.(!!) and (=:=) = Options.(=:=) in
  let module W = CommonWeb in
  let t s expected f = test ~s:("lists of the web: " ^ s) (fun () ->
    let r = f () in if r <> expected then failwith r) in
  let url = "http://192.0.2.1/hublist.xml.bz2" in
  let lines f = count_log_lines (fun lines -> f (); lines ()) in
  let old = !!CommonOptions.enable_directconnect in
  let reason () = match W.kind_not_used "hublist" with Some s -> s | None -> "used" in
  CommonOptions.enable_directconnect =:= true;
  t "network on" "used" reason;
  CommonOptions.enable_directconnect =:= false;
  t "network off" "Direct Connect is off" reason;
  CommonOptions.web_infos_add "hublist" 0 url;
  t "not downloaded nor in the log" "0" (fun () ->
    string_of_int (lines (fun () -> W.load_web_infos true false)));
  t "asked for: says why" "1" (fun () ->
    string_of_int (lines (fun () -> W.load_web_infos false true)));
  CommonOptions.web_infos_remove url;
  CommonOptions.enable_directconnect =:= old

let test_ftruncate () =
  let t s expected name sparse size =
    test ~s:("size of a file: " ^ s) (fun () ->
      let fd = Unix.openfile name [Unix.O_RDWR; Unix.O_CREAT] 0o600 in
      let r = try Unix2.c_ftruncate64 fd size sparse; Int64.to_string (Unix2.c_getfdsize64 fd)
        with Unix.Unix_error (e, _, _) -> Unix.error_message e in
      Unix.close fd;
      if r <> expected then failwith r) in
  let name = Filename.temp_file "mldonkey_test" "" in
  List.iter (fun (sparse, s) ->
    t ("longer" ^ s) "100000" name sparse 100000L;
    t ("the same" ^ s) "100000" name sparse 100000L;
    t ("shorter" ^ s) "10" name sparse 10L) [true, ", sparse"; false, ""];
  Sys.remove name;
  (* always full *)
  if Sys.file_exists "/dev/full" then
    t "disk full" (Unix.error_message Unix.ENOSPC) "/dev/full" true 1000L

let test_tigertree () =
  let module C = CommonUploads in
  let t s expected f = test ~s:("tigertree: " ^ s) (fun () ->
      let r = try f () with Failure e -> e in
      if r <> expected then failwith (sprintf "got %S, expected %S" r expected)) in
  let mb = C.tiger_block_size in
  t "blocks" "1 1 2 2 3" (fun () ->
    String.concat " " (List.map (fun n -> string_of_int (C.tiger_blocks n))
      [ 1L; mb; Int64.succ mb; Int64.mul 2L mb; Int64.succ (Int64.mul 2L mb) ]));
  let leaf c = Md4.TigerTree.direct_of_string (String.make 24 c) in
  let leaves = [| leaf 'a'; leaf 'b'; leaf 'c' |] in
  let root = C.tiger_of_array leaves in
  let s = Md4.TigerTree.direct_to_string in
  let ttr = s root ^ String.make 48 'x' ^ String.concat "" (List.map s (Array.to_list leaves)) in
  let load root ttr =
    let uids = [ CommonTypes.Uid.create (CommonTypes.TigerTree root) ] in
    if C.tiger_of_ttr 3 uids ttr = leaves then "loaded" else "wrong hashes" in
  t "good" "loaded" (fun () -> load root ttr);
  t "other file" "Tigertree of another file" (fun () -> load (leaf 'd') ttr);
  t "too short" "Tigertree too short" (fun () -> load root (String.sub ttr 0 100));
  let record flags kind id data =
    let len n = sprintf "%c%c" (Char.chr (n lsr 8)) (Char.chr (n land 255)) in
    let pad s = s ^ String.make ((4 - String.length s land 3) land 3) '\000' in
    sprintf "%c\032\000\000%s%s\000\000%s%s%s%s" flags (len (String.length id))
      (len (String.length kind)) (len (String.length data)) (pad id) (pad kind) (pad data) in
  let xml = record '\012' "text/xml" "" "<hashtree/>" in
  let dime =
    xml ^ record '\010' "http://open-content.net/spec/thex/breadthfirst" "uuid:1" (ttr ^ "more") in
  t "dime" "loaded" (fun () -> load root (C.dime_tigertree dime));
  t "dime without tree" "No tigertree in the DIME message" (fun () -> C.dime_tigertree xml);
  t "dime empty" "No tigertree in the DIME message" (fun () -> C.dime_tigertree "");
  for i = 0 to String.length dime - 1 do
    match C.dime_tigertree (String.sub dime 0 i) with
    | (_ : string) -> t "dime cut" "refused" (fun () -> string_of_int i)
    | exception Failure _ -> ()
    | exception e -> t "dime cut" "refused" (fun () -> sprintf "%d: %s" i (Printexc.to_string e))
  done;
  (* what the core sends *)
  let ttr = C.make_tiger_tree leaves in
  let sent = C.dime_of_tigertree (Int64.succ (Int64.mul 2L mb)) ttr in
  t "dime sent" "loaded" (fun () -> load root (C.dime_tigertree sent));
  t "dime sent, size and depth" "true true true" (fun () ->
    String.concat " " (List.map (fun s -> string_of_bool (String2.subcontains sent s))
      [ "<file size=\"2097153\" segmentsize=\"1024\"/>"; "depth=\"2\"";
        "outputsize=\"24\"" ]));
  t "dime too long" "DIME record too long" (fun () ->
    C.dime_tigertree ("\012\032" ^ String.make 6 '\000' ^ "\255\255\255\255"))

let test_http_token () =
  let module T = Http_token in
  let t s f expected text =
    test ~s:("HTTP token: " ^ s) (fun () ->
      let r = f "T" text in
      if r <> expected then failwith (sprintf "got %s" r)) in
  let html s = t s T.add_to_html and script s = t s T.add_to_script in
  let same s text = html s text text in
  html "link" {|<a href="submit?token=T&amp;q=vd">x</a>|} {|<a href="submit?q=vd">x</a>|};
  html "link from the root" {|<A HREF='/submit?token=T&amp;q=vd'>|} {|<A HREF='/submit?q=vd'>|};
  html "no quotes" {|<a href=files?token=T&amp;cancel=1>|} {|<a href=files?cancel=1>|};
  html "frame" {|<iframe width="1" src="submit?token=T&amp;q=x">|} {|<iframe width="1" src="submit?q=x">|};
  html "onclick" {|<td title="a" onClick="location.href='submit?token=T&q=vd+1';return true;">|}
    {|<td title="a" onClick="location.href='submit?q=vd+1';return true;">|};
  html "javascript:" {|<a href="javascript:f('submit?token=T&q=x')">|} {|<a href="javascript:f('submit?q=x')">|};
  html "form" {|<form name=a action="files" target=b><input type=hidden name=token value=T><input>|}
    {|<form name=a action="files" target=b><input>|};
  html "form without quotes" {|<FORM action=submit><input type=hidden name=token value=T>|} {|<FORM action=submit>|};
  html "script" {|<script>if (a<b) x='submit?token=T&q=' + v;</script><a href="submit?token=T&amp;q=1">|}
    {|<script>if (a<b) x='submit?q=' + v;</script><a href="submit?q=1">|};
  html "two" {|<a href="submit?token=T&amp;q=1"><b>'submit?q=2'</b><a href="submit?token=T&amp;q=3">|}
    {|<a href="submit?q=1"><b>'submit?q=2'</b><a href="submit?q=3">|};
  same "other site" {|<a href="http://evil.example/submit?q=1">|};
  same "other site with a link of ours" {|<a href="http://evil.example/?x='submit?q=1">|};
  same "other site after the scheme" {|<a href="//evil.example/submit?q=1">|};
  same "form of another site" {|<form action="http://evil.example/submit">|};
  same "other pages" {|<a href="submitted?q=1"><a href="submit"><a href="h.css">|};
  same "text" {|"submit?q=1" <!-- <a href="submit?q=1"> --> x < y|};
  List.iter (same "broken page") ["<"; "<a"; "<a href"; "<a href="; {|<a href="x|}; "<a ="; "<!--"; "<!-->"; "</a"; "<a / = >"; "<script"; "<script>"; "<>"; ""];
  script "string" {|a("submit?token=T&" + cmd)|} {|a("submit?" + cmd)|};
  script "form" {|w("<form action=submit target=x><input type=hidden name=token value=T> ")|}
    {|w("<form action=submit target=x> ")|};
  script "other site" {|a('http://evil.example/submit?q=1')|} {|a('http://evil.example/submit?q=1')|};
  test ~s:"HTTP token: take" (fun () ->
    assert (T.take ["token", "T"; "q", "vd"] = (Some "T", ["q", "vd"]));
    assert (T.take ["q", "vd"] = (None, ["q", "vd"])))

let () =
(*   let _ = Ip.addr_of_string "dchub://83.102.255.226" in *)
(*   let _ = Url.of_string "/submit?q=dcn+dchub://example.com+411" in *)
  test_magnet ();
  test_shorten ();
  test_dc_parse ();
  test_hmac_md5 ();
  test_http_origin ();
  test_http_token ();
  test_shell_urls ();
  test_gui_decimals ();
  test_permissions ();
  test_log_passwords ();
  test_torrent_names ();
  test_dht ();
  test_options_twice ();
  test_tracker_counters ();
  test_donkey ();
  test_media ();
  test_secure_identity ();
  test_give_root_file ();
  test_web_kinds ();
  test_ftruncate ();
  test_tigertree ();
  test_other_host ();
  test_announced_ip ();
  test_ip_of_string ();
  test_archives ();
  test_xml ();
  test_http_request ();
  test_https_urls ();
  test_location_url ();
  test_directory_error ();
  test_mail ();
  test_valid_peer ();
  test_exchange_of_peers ();
  test_bootstrap_nodes ();
  test_login ();
  test_password_hash ();
  test_bad_password_message ();
  pr "Tests finished, failed: %d" !failures;
  if !failures > 0 then exit 1
