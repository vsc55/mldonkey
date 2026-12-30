
open Printf

let pr fmt = ksprintf print_endline fmt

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
      pr "Test%s failed: %s" msg (Printexc2.to_string exn)

let test1 ?n ?s f x = test ?n ?s (fun () -> f x)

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

let () =
(*   let _ = Ip.addr_of_string "dchub://83.102.255.226" in *)
(*   let _ = Url.of_string "/submit?q=dcn+dchub://example.com+411" in *)
  test_magnet ();
  test_shorten ();
  test_dc_parse ();
  test_hmac_md5 ();
  test_http_origin ();
  test_shell_urls ();
  pr "Tests finished";
  ()
