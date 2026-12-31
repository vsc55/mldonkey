(* The tests of FastTrack: only in `make check` with --enable-fasttrack, before the ones
   of tests.ml *)

let failures = ref 0

let test s f =
  try f () with e ->
    incr failures;
    Printf.printf "Test FastTrack cipher: %S failed: %s\n%!" s (Printexc2.to_string e)

let () =
  let module N = FasttrackNetwork in
  let t s expected f = test s (fun () ->
      let r = try f (); "done" with Invalid_argument _ -> "refused" in
      if r <> expected then failwith (Printf.sprintf "%s, expected %s" r expected)) in
  let cipher () =
    let c = N.create_cipher () in
    N.set_cipher c 0x12345678l 0x29;
    N.init_cipher c;
    c in
  let c = cipher () in
  let b = Bytes.make 12 'a' in
  t "apply" "done" (fun () -> N.apply_cipher c b 2 10);
  t "apply after the end" "refused" (fun () -> N.apply_cipher c b 3 10);
  t "apply before the start" "refused" (fun () -> N.apply_cipher c b (-1) 4);
  t "negative length" "refused" (fun () -> N.apply_cipher c b 4 (-1));
  t "set" "done" (fun () -> N.cipher_packet_set c b 4);
  t "set after the end" "refused" (fun () -> N.cipher_packet_set c b 5);
  t "get" "done" (fun () -> N.get_cipher_from_packet (Bytes.to_string b) 4 (cipher ()));
  t "get after the end" "refused" (fun () -> N.get_cipher_from_packet "1234567" 0 (cipher ()));
  t "set and get" "done" (fun () ->
    let c = cipher () and d = cipher () in
    N.cipher_packet_set c b 0;
    N.get_cipher_from_packet (Bytes.to_string b) 0 d;
    N.init_cipher d;
    let s = Bytes.of_string "some text" in
    N.apply_cipher c s 0 9;
    if Bytes.to_string s = "some text" then failwith "not ciphered";
    N.apply_cipher d s 0 9;
    if Bytes.to_string s <> "some text" then failwith "not the same cipher");
  t "freed" "refused" (fun () -> let c = cipher () in N.cipher_free c; N.cipher_free c; N.init_cipher c);
  Printf.printf "Tests of FastTrack finished, failed: %d\n%!" !failures;
  if !failures > 0 then exit 1
