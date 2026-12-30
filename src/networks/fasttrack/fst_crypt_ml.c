/* Copyright 2001, 2002 b8_bavard, b8_fee_carabine, INRIA */
/*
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
    Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA
*/

#include "fst_crypt.h"

#include <sys/types.h>
#include <unistd.h>
#include <string.h>

#include "caml/mlvalues.h"
#include "caml/fail.h"
#include "caml/alloc.h"
#include "caml/custom.h"

#if defined(__MINGW32__)
typedef unsigned int uint;
#include <winsock.h>
#else
#include <netinet/in.h>
#endif
/************************************************************************/


/*                    Functions for MLdonkey                            */


/************************************************************************/

/* the cipher is kept in a custom block: a raw C pointer is not a valid
   OCaml value (OCaml 5 has no naked pointers) */
#define Cipher_val(v) (*((FSTCipher **) Data_custom_val(v)))

static void ml_cipher_finalize(value v)
{
  if (Cipher_val(v) != NULL) {
    fst_cipher_free(Cipher_val(v));
    Cipher_val(v) = NULL;
  }
}

/* same order as the raw pointers were compared before */
static int ml_cipher_compare(value v1, value v2)
{
  FSTCipher *c1 = Cipher_val(v1), *c2 = Cipher_val(v2);
  return (c1 < c2) ? -1 : (c1 > c2) ? 1 : 0;
}

static struct custom_operations ml_cipher_ops = {
  "org.mldonkey.fst_cipher",
  ml_cipher_finalize,
  ml_cipher_compare,
  custom_hash_default,
  custom_serialize_default,
  custom_deserialize_default
};

value ml_create_cipher(value unit)
{
  FSTCipher *cipher = fst_cipher_create();
  value v;

  if (cipher == NULL) failwith("ml_create_cipher: out of memory");
  v = alloc_custom(&ml_cipher_ops, sizeof(FSTCipher *), 0, 1);
  Cipher_val(v) = cipher;
  return v;
}

/* the cipher of a value: a freed one can't be used */
static FSTCipher *get_cipher(value v)
{
  FSTCipher *cipher = Cipher_val(v);
  if (cipher == NULL) caml_invalid_argument("fst_cipher: already freed");
  return cipher;
}

/* the address of len bytes at pos, that must be inside of the string */
static unsigned char *get_range(value s_v, value pos_v, intnat len)
{
  intnat pos = Long_val(pos_v);
  intnat size = caml_string_length(s_v);
  if (pos < 0 || len < 0 || pos > size || len > size - pos)
    caml_invalid_argument("fst_cipher: out of the string");
  return (unsigned char *) String_val(s_v) + pos;
}

static unsigned int get_uint32(const unsigned char *s)
{
  unsigned int n;
  memcpy(&n, s, sizeof(n));
  return ntohl(n);
}

static void set_uint32(unsigned char *s, unsigned int n)
{
  n = htonl(n);
  memcpy(s, &n, sizeof(n));
}

value ml_apply_cipher(value cipher_v, value s_v, value pos_v, value len_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);
  intnat len = Long_val(len_v);
  unsigned char *s = get_range(s_v, pos_v, len);

  fst_cipher_crypt(cipher, s, len);

  return Val_unit;
}

value ml_init_cipher(value cipher_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);
  fst_cipher_init(cipher, cipher->seed, cipher->enc_type);

  return Val_unit;
}

value ml_set_cipher(value cipher_v, value seed_v, value encode_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);
  unsigned int seed = Int32_val(seed_v);
  unsigned int encode = Int_val(encode_v);

/*  printf("ml_set_cipher %X seed:%X enc_type: %X\n", cipher, seed, encode); */

  cipher->enc_type = encode;
  cipher->seed = seed;

  return Val_unit;
}

value ml_cipher_packet_get(value s_v, value pos_v, value in_cipher_v)
{
  FSTCipher* in_cipher = get_cipher(in_cipher_v);
  unsigned char *s = get_range(s_v, pos_v, 8);
  unsigned int seed;
  unsigned int enc_type;

/*
  printf("ml_cipher_packet_get IN:%X OUT:%X pos %d\n", in_cipher, out_cipher, pos);

  printf("out seed:%X enc_type: %X\n", out_cipher->seed, out_cipher->enc_type);
*/

  seed = get_uint32(s);
  enc_type = get_uint32(s+4);
  enc_type = fst_cipher_mangle_enc_type (seed, enc_type);

  in_cipher->seed = seed;
  in_cipher->enc_type = enc_type;
/*  printf("in seed:%X enc_type: %X\n", seed, out_cipher->enc_type);  */

/*  if(enc_type > 0x29)    failwith ("ERROR: unsupported encryption"); */

  return Val_unit;
}

value ml_xor_ciphers(value out_cipher_v, value in_cipher_v){
  FSTCipher* in_cipher = get_cipher(in_cipher_v);
  FSTCipher* out_cipher = get_cipher(out_cipher_v);

  out_cipher->seed ^= in_cipher->seed; /* xor send cipher with received seed */

  /* the correct behaviour here is to use the enc_type the supernode sent
   * us for out_cipher too.
   */
  out_cipher->enc_type = in_cipher->enc_type;

  return Val_unit;
}

value ml_xor_ciphers2(value out_cipher_v, value in_cipher_v){
  FSTCipher* in_cipher = get_cipher(in_cipher_v);
  FSTCipher* out_cipher = get_cipher(out_cipher_v);
  unsigned int seed = out_cipher->seed;

  out_cipher->seed ^= in_cipher->seed; /* xor send cipher with received seed */
  in_cipher->seed ^= seed;
  fst_cipher_init(out_cipher, out_cipher->seed, out_cipher->enc_type);

  return Val_unit;
}


value ml_cipher_packet_set(value cipher_v, value s_v, value pos_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);
  unsigned char *s = get_range(s_v, pos_v, 8);

  set_uint32(s, cipher->seed);
  set_uint32(s+4,
    fst_cipher_mangle_enc_type(cipher->seed, cipher->enc_type));

  return Val_unit;
}

value ml_cipher_enc_type(value cipher_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);

  return Val_int(cipher->enc_type);
}

value ml_cipher_packet_set_xored(value cipher_v, value s_v, value pos_v, value xor_cipher_v)
{
  FSTCipher* cipher = get_cipher(cipher_v);
  FSTCipher* xor_cipher = get_cipher(xor_cipher_v);
  unsigned char *s = get_range(s_v, pos_v, 8);
  unsigned int seed = cipher->seed;

  seed ^= xor_cipher->seed;
  set_uint32(s, seed);
  set_uint32(s+4,
    fst_cipher_mangle_enc_type(cipher->seed, cipher->enc_type));

  return Val_unit;
}


value ml_cipher_free(value cipher_v)
{
  FSTCipher* cipher = Cipher_val(cipher_v);
  /* NULL: not freed again by the finalizer */
  if (cipher != NULL) fst_cipher_free(cipher);
  Cipher_val(cipher_v) = NULL;

  return Val_unit;
}
