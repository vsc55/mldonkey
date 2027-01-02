/* TLS with GnuTLS. It doesn't touch the sockets: what arrives is given to
   ml_tls_feed, and what has to be sent is taken from ml_tls_output. So nothing
   here waits, and the limits of bandwidth are the ones of the socket. */

#include "../../../config/config.h"

#include <caml/mlvalues.h>
#include <caml/memory.h>
#include <caml/alloc.h>
#include <caml/custom.h>
#include <caml/fail.h>

#ifndef HAVE_GNUTLS

static value no_tls(void)
{
  caml_failwith("this core was built without TLS");
  return Val_unit;
}

value ml_tls_available(value unit) { return Val_false; }
value ml_tls_client(value host) { return no_tls(); }
value ml_tls_credentials(value cert, value key) { return no_tls(); }
value ml_tls_server(value cred) { return no_tls(); }
value ml_tls_feed(value c, value s, value pos, value len) { return no_tls(); }
value ml_tls_eof(value c) { return no_tls(); }
value ml_tls_handshake(value c) { return no_tls(); }
value ml_tls_read(value c, value s, value pos, value len) { return no_tls(); }
value ml_tls_write(value c, value s, value pos, value len) { return no_tls(); }
value ml_tls_output(value c, value s, value pos, value len) { return no_tls(); }
value ml_tls_sent(value c, value len) { return no_tls(); }
value ml_tls_to_send(value c) { return no_tls(); }
value ml_tls_bye(value c) { return no_tls(); }
value ml_tls_error(value c) { return no_tls(); }
value ml_tls_problems(value c) { return no_tls(); }
value ml_tls_free(value c) { return no_tls(); }
value ml_tls_self_signed(value names, value days) { return no_tls(); }

#else

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <gnutls/gnutls.h>
#include <gnutls/x509.h>
#include <gnutls/crypto.h>

/* The old versions are not safe, and some systems still have them in their
   default */
#define NOT_OLD "-VERS-TLS1.0:-VERS-TLS1.1"

typedef struct {
  unsigned char *data;
  size_t pos, len, size;
} queue;

/* a connection keeps the certificate that it uses, also if it is loaded again */
typedef struct {
  gnutls_certificate_credentials_t cred;
  int users;
} credentials;

typedef struct {
  gnutls_session_t session;
  credentials *cred;
  char *host; /* of a client: GnuTLS keeps the pointer */
  queue in, out;
  int eof;
  int starved; /* everything that arrived was read, and it is not enough */
  int error; /* the last one of GnuTLS that ends the connection */
} connection;

#define Conn_val(v) (*((connection **) Data_custom_val(v)))
#define Cred_val(v) (*((credentials **) Data_custom_val(v)))

/* After a message of TLS itself, as a ticket of 1.3, GnuTLS says AGAIN although
   there is more to read: nothing would call it until more data arrives */
#define TRY_AGAIN(c, r) \
  ((r) < 0 && !gnutls_error_is_fatal(r) && ((r) != GNUTLS_E_AGAIN || !(c)->starved))

/* ---------------------------------------------------------------- queues */

static int queue_add(queue *q, const void *data, size_t len)
{
  if (q->len == 0) q->pos = 0;
  if (q->pos + q->len + len > q->size) {
    if (q->pos > 0) {
      memmove(q->data, q->data + q->pos, q->len);
      q->pos = 0;
    }
    if (q->len + len > q->size) {
      size_t size = 2 * q->size > q->len + len ? 2 * q->size : q->len + len;
      unsigned char *p = realloc(q->data, size);
      if (p == NULL) return 0;
      q->data = p;
      q->size = size;
    }
  }
  memcpy(q->data + q->pos + q->len, data, len);
  q->len += len;
  return 1;
}

static void queue_used(queue *q, size_t len)
{
  q->pos += len;
  q->len -= len;
  /* most of the connections are idle most of the time */
  if (q->len == 0) {
    free(q->data);
    memset(q, 0, sizeof(*q));
  }
}

static ssize_t push(gnutls_transport_ptr_t ptr, const void *data, size_t len)
{
  connection *c = ptr;
  if (!queue_add(&c->out, data, len)) {
    gnutls_transport_set_errno(c->session, ENOMEM);
    return -1;
  }
  return len;
}

static ssize_t pull(gnutls_transport_ptr_t ptr, void *data, size_t len)
{
  connection *c = ptr;
  if (c->in.len == 0) {
    c->starved = !c->eof;
    if (c->eof) return 0;
    gnutls_transport_set_errno(c->session, EAGAIN);
    return -1;
  }
  if (len > c->in.len) len = c->in.len;
  memcpy(data, c->in.data + c->in.pos, len);
  queue_used(&c->in, len);
  return len;
}

static int pull_timeout(gnutls_transport_ptr_t ptr, unsigned int ms)
{
  connection *c = ptr;
  c->starved = c->in.len == 0 && !c->eof;
  return !c->starved;
}

/* -------------------------------------------------------------- the values */

static void credentials_free(credentials *cred)
{
  if (cred != NULL && --cred->users == 0) {
    gnutls_certificate_free_credentials(cred->cred);
    free(cred);
  }
}

static void connection_free(connection *c)
{
  if (c == NULL) return;
  if (c->session != NULL) gnutls_deinit(c->session);
  credentials_free(c->cred);
  free(c->host);
  free(c->in.data);
  free(c->out.data);
  free(c);
}

static void finalize_conn(value v)
{
  connection_free(Conn_val(v));
  Conn_val(v) = NULL;
}

static void finalize_cred(value v)
{
  credentials_free(Cred_val(v));
  Cred_val(v) = NULL;
}

static struct custom_operations conn_ops = {
  "mldonkey.tls", finalize_conn, custom_compare_default, custom_hash_default,
  custom_serialize_default, custom_deserialize_default
};

static struct custom_operations cred_ops = {
  "mldonkey.tls_credentials", finalize_cred, custom_compare_default,
  custom_hash_default, custom_serialize_default, custom_deserialize_default
};

static connection *get(value v)
{
  connection *c = Conn_val(v);
  if (c == NULL) caml_failwith("TLS: the connection was already closed");
  return c;
}

static void fail(const char *what, int error)
{
  char s[300];
  snprintf(s, sizeof(s), "%s: %s", what, gnutls_strerror(error));
  caml_failwith(s);
}

value ml_tls_available(value unit) { return Val_true; }

/* ------------------------------------------------------------- certificates */

/* The authorities that the system trusts. SSL_CERT_FILE is another file with
   them, as for OpenSSL, curl and others. They are read again after a day: the
   core runs for months, and the system changes them. */
static credentials *authorities(void)
{
  static credentials *all = NULL;
  static time_t since;
  time_t now = time(NULL);
  const char *file = getenv("SSL_CERT_FILE");
  credentials *cred;
  int r;

  if (all != NULL && now >= since && now - since < 86400) return all;
  cred = malloc(sizeof(*cred));
  if (cred == NULL) caml_raise_out_of_memory();
  cred->users = 1;
  r = gnutls_certificate_allocate_credentials(&cred->cred);
  if (r < 0) {
    free(cred);
    fail("TLS", r);
  }
  /* without any, each certificate is refused as of an unknown authority */
  if (file != NULL && *file != 0)
    gnutls_certificate_set_x509_trust_file(cred->cred, file, GNUTLS_X509_FMT_PEM);
  else
    gnutls_certificate_set_x509_system_trust(cred->cred);
  credentials_free(all);
  all = cred;
  since = now;
  return all;
}

/* certificate (with the ones of its authorities) -> key: PEM files */
value ml_tls_credentials(value cert_v, value key_v)
{
  CAMLparam2(cert_v, key_v);
  CAMLlocal1(v);
  credentials *cred;
  int r;

  v = caml_alloc_custom(&cred_ops, sizeof(credentials *), 0, 1);
  Cred_val(v) = NULL;
  cred = malloc(sizeof(*cred));
  if (cred == NULL) caml_raise_out_of_memory();
  cred->users = 1;
  r = gnutls_certificate_allocate_credentials(&cred->cred);
  if (r < 0) {
    free(cred);
    fail("TLS", r);
  }
  Cred_val(v) = cred;
  r = gnutls_certificate_set_x509_key_file(cred->cred, String_val(cert_v),
    String_val(key_v), GNUTLS_X509_FMT_PEM);
  if (r < 0) fail("the certificate can't be used", r);
  gnutls_certificate_set_known_dh_params(cred->cred, GNUTLS_SEC_PARAM_MEDIUM);
  CAMLreturn(v);
}

/* ------------------------------------------------------------- connections */

static connection *create(value v, credentials *cred, unsigned int flags)
{
  connection *c = calloc(1, sizeof(*c));
  int r;

  if (c == NULL) caml_raise_out_of_memory();
  Conn_val(v) = c;
  r = gnutls_init(&c->session, flags | GNUTLS_NONBLOCK | GNUTLS_NO_SIGNAL);
  if (r < 0) {
    c->session = NULL;
    fail("TLS", r);
  }
  cred->users++;
  c->cred = cred;
  r = gnutls_set_default_priority_append(c->session, NOT_OLD, NULL, 0);
  if (r < 0) r = gnutls_set_default_priority(c->session);
  if (r >= 0)
    r = gnutls_credentials_set(c->session, GNUTLS_CRD_CERTIFICATE, cred->cred);
  if (r < 0) fail("TLS", r);
  gnutls_transport_set_ptr(c->session, c);
  gnutls_transport_set_push_function(c->session, push);
  gnutls_transport_set_pull_function(c->session, pull);
  gnutls_transport_set_pull_timeout_function(c->session, pull_timeout);
  /* the time is the one of the socket */
  gnutls_handshake_set_timeout(c->session, 0);
  return c;
}

static int is_ip(const char *host)
{
  return strchr(host, ':') != NULL || host[strspn(host, "0123456789.")] == 0;
}

/* The certificate must be of this host: its name, or its IP address */
value ml_tls_client(value host_v)
{
  CAMLparam1(host_v);
  CAMLlocal1(v);
  connection *c;
  int r = 0;

  v = caml_alloc_custom(&conn_ops, sizeof(connection *), 1, 200);
  Conn_val(v) = NULL;
  c = create(v, authorities(), GNUTLS_CLIENT);
  c->host = strdup(String_val(host_v));
  if (c->host == NULL) caml_raise_out_of_memory();
  /* the addresses are never sent */
  if (!is_ip(c->host))
    r = gnutls_server_name_set(c->session, GNUTLS_NAME_DNS, c->host, strlen(c->host));
  if (r < 0) fail("TLS", r);
  gnutls_session_set_verify_cert(c->session, c->host, 0);
  CAMLreturn(v);
}

value ml_tls_server(value cred_v)
{
  CAMLparam1(cred_v);
  CAMLlocal1(v);
  connection *c;

  v = caml_alloc_custom(&conn_ops, sizeof(connection *), 1, 200);
  Conn_val(v) = NULL;
  c = create(v, Cred_val(cred_v), GNUTLS_SERVER);
  gnutls_certificate_server_set_request(c->session, GNUTLS_CERT_IGNORE);
  CAMLreturn(v);
}

value ml_tls_feed(value v, value s, value pos, value len)
{
  if (!queue_add(&get(v)->in, &Byte_u(s, Long_val(pos)), Long_val(len)))
    caml_raise_out_of_memory();
  return Val_unit;
}

value ml_tls_eof(value v)
{
  get(v)->eof = 1;
  return Val_unit;
}

/* 1: done. 0: it needs more data. -1: error */
value ml_tls_handshake(value v)
{
  connection *c = get(v);
  int r;

  do {
    c->starved = 0;
    r = gnutls_handshake(c->session);
  } while (TRY_AGAIN(c, r));
  if (r == GNUTLS_E_SUCCESS) return Val_int(1);
  if (r == GNUTLS_E_AGAIN) return Val_int(0);
  c->error = r;
  /* the other side wants to know why */
  gnutls_alert_send_appropriate(c->session, r);
  return Val_int(-1);
}

/* The bytes that were read. 0: it needs more data. -1: the other side has
   finished. -2: error, and GNUTLS_E_PREMATURE_TERMINATION is one: it was cut */
value ml_tls_read(value v, value s, value pos, value len)
{
  connection *c = get(v);
  ssize_t r;

  do {
    c->starved = 0;
    r = gnutls_record_recv(c->session, &Byte_u(s, Long_val(pos)), Long_val(len));
  } while (TRY_AGAIN(c, r));
  if (r > 0) return Val_long(r);
  if (r == 0) return Val_int(-1);
  if (r == GNUTLS_E_AGAIN) return Val_int(0);
  c->error = r;
  return Val_int(-2);
}

/* All of it, or -1 */
value ml_tls_write(value v, value s, value pos_v, value len_v)
{
  connection *c = get(v);
  size_t pos = Long_val(pos_v), len = Long_val(len_v);

  while (len > 0) {
    ssize_t r = gnutls_record_send(c->session, &Byte_u(s, pos), len);
    if (r < 0) {
      if (!gnutls_error_is_fatal(r)) continue;
      c->error = r;
      return Val_int(-1);
    }
    pos += r;
    len -= r;
  }
  return len_v;
}

/* Copies what has to be sent, and ml_tls_sent says how much was sent */
value ml_tls_output(value v, value s, value pos, value len_v)
{
  connection *c = get(v);
  size_t len = Long_val(len_v);

  if (len > c->out.len) len = c->out.len;
  if (len > 0) memcpy(&Byte_u(s, Long_val(pos)), c->out.data + c->out.pos, len);
  return Val_long(len);
}

value ml_tls_sent(value v, value len)
{
  queue_used(&get(v)->out, Long_val(len));
  return Val_unit;
}

value ml_tls_to_send(value v)
{
  return Val_long(get(v)->out.len);
}

/* says that nothing else will be sent */
value ml_tls_bye(value v)
{
  gnutls_bye(get(v)->session, GNUTLS_SHUT_WR);
  return Val_unit;
}

value ml_tls_error(value v)
{
  CAMLparam1(v);
  connection *c = get(v);
  char s[300];

  if (c->error == GNUTLS_E_FATAL_ALERT_RECEIVED) {
    const char *alert = gnutls_alert_get_name(gnutls_alert_get(c->session));
    snprintf(s, sizeof(s), "the other side refuses it: %s", alert ? alert : "unknown alert");
  } else
    snprintf(s, sizeof(s), "%s", gnutls_strerror(c->error));
  CAMLreturn(caml_copy_string(s));
}

static int is_self_signed(gnutls_session_t session)
{
  unsigned int n = 0;
  const gnutls_datum_t *certs = gnutls_certificate_get_peers(session, &n);
  gnutls_x509_crt_t crt;
  int self = 0;

  if (certs == NULL || n == 0 || gnutls_x509_crt_init(&crt) < 0) return 0;
  if (gnutls_x509_crt_import(crt, &certs[0], GNUTLS_X509_FMT_DER) >= 0)
    self = gnutls_x509_crt_check_issuer(crt, crt) != 0;
  gnutls_x509_crt_deinit(crt);
  return self;
}

/* Why the certificate of the server is not accepted: a sum of the numbers in
   tls.ml, and 0 if the problem is another one */
value ml_tls_problems(value v)
{
  connection *c = get(v);
  unsigned int status, known;
  int res = 0;

  if (c->error != GNUTLS_E_CERTIFICATE_VERIFICATION_ERROR) return Val_int(0);
  status = gnutls_session_get_verify_cert_status(c->session);
  known = GNUTLS_CERT_INVALID | GNUTLS_CERT_SIGNER_NOT_FOUND | GNUTLS_CERT_EXPIRED
    | GNUTLS_CERT_NOT_ACTIVATED | GNUTLS_CERT_UNEXPECTED_OWNER;
  if (status & GNUTLS_CERT_SIGNER_NOT_FOUND) res |= is_self_signed(c->session) ? 2 : 1;
  if (status & GNUTLS_CERT_EXPIRED) res |= 4;
  if (status & GNUTLS_CERT_NOT_ACTIVATED) res |= 8;
  if (status & GNUTLS_CERT_UNEXPECTED_OWNER) res |= 16;
  if ((status & ~known) || res == 0) res |= 64;
  return Val_int(res);
}

/* the memory of a closed connection doesn't wait for the GC */
value ml_tls_free(value v)
{
  finalize_conn(v);
  return Val_unit;
}

/* ----------------------------------------------- a certificate of our own */

#define CHECK(call) if ((r = (call)) < 0) goto end

static int make_certificate(value names, long days, gnutls_datum_t *cert, gnutls_datum_t *key)
{
  gnutls_x509_privkey_t k = NULL;
  gnutls_x509_crt_t crt = NULL;
  unsigned char serial[16], id[20];
  size_t id_len = sizeof(id);
  time_t now = time(NULL);
  int r, first = 1;

  CHECK(gnutls_x509_privkey_init(&k));
  CHECK(gnutls_x509_crt_init(&crt));
  CHECK(gnutls_x509_privkey_generate(k, GNUTLS_PK_ECDSA,
    GNUTLS_CURVE_TO_BITS(GNUTLS_ECC_CURVE_SECP256R1), 0));
  CHECK(gnutls_x509_crt_set_version(crt, 3));
  CHECK(gnutls_rnd(GNUTLS_RND_NONCE, serial, sizeof(serial)));
  serial[0] = (serial[0] & 0x7f) | 0x40; /* a positive number */
  CHECK(gnutls_x509_crt_set_serial(crt, serial, sizeof(serial)));
  CHECK(gnutls_x509_crt_set_activation_time(crt, now - 86400));
  CHECK(gnutls_x509_crt_set_expiration_time(crt, now + days * 86400));
  CHECK(gnutls_x509_crt_set_key(crt, k));
  CHECK(gnutls_x509_crt_set_basic_constraints(crt, 0, -1));
  CHECK(gnutls_x509_crt_set_key_usage(crt, GNUTLS_KEY_DIGITAL_SIGNATURE));
  CHECK(gnutls_x509_crt_set_key_purpose_oid(crt, GNUTLS_KP_TLS_WWW_SERVER, 0));
  CHECK(gnutls_x509_crt_get_key_id(crt, 0, id, &id_len));
  CHECK(gnutls_x509_crt_set_subject_key_id(crt, id, id_len));
  for (; names != Val_emptylist; names = Field(names, 1)) {
    const char *name = String_val(Field(names, 0));
    if (first)
      CHECK(gnutls_x509_crt_set_dn_by_oid(crt, GNUTLS_OID_X520_COMMON_NAME, 0, name, strlen(name)));
    if (is_ip(name)) {
      unsigned int b[4];
      unsigned char ip[4];
      int i;
      if (sscanf(name, "%u.%u.%u.%u", b, b + 1, b + 2, b + 3) != 4) continue;
      for (i = 0; i < 4; i++) ip[i] = b[i];
      r = gnutls_x509_crt_set_subject_alt_name(crt, GNUTLS_SAN_IPADDRESS, ip, 4,
        first ? GNUTLS_FSAN_SET : GNUTLS_FSAN_APPEND);
    } else
      r = gnutls_x509_crt_set_subject_alt_name(crt, GNUTLS_SAN_DNSNAME, name, strlen(name),
        first ? GNUTLS_FSAN_SET : GNUTLS_FSAN_APPEND);
    if (r < 0) goto end;
    first = 0;
  }
  CHECK(gnutls_x509_crt_sign2(crt, crt, k, GNUTLS_DIG_SHA256, 0));
  CHECK(gnutls_x509_crt_export2(crt, GNUTLS_X509_FMT_PEM, cert));
  CHECK(gnutls_x509_privkey_export2_pkcs8(k, GNUTLS_X509_FMT_PEM, NULL, 0, key));
end:
  if (crt != NULL) gnutls_x509_crt_deinit(crt);
  if (k != NULL) gnutls_x509_privkey_deinit(k);
  return r;
}

/* names and addresses, the first one is its main name -> days -> PEM with the
   certificate and its key */
value ml_tls_self_signed(value names, value days)
{
  CAMLparam2(names, days);
  CAMLlocal1(res);
  gnutls_datum_t cert = { NULL, 0 }, key = { NULL, 0 };
  int r = make_certificate(names, Long_val(days), &cert, &key);

  if (r >= 0) {
    res = caml_alloc_string(cert.size + key.size);
    memcpy(&Byte(res, 0), cert.data, cert.size);
    memcpy(&Byte(res, cert.size), key.data, key.size);
  }
  gnutls_free(cert.data);
  if (key.data != NULL) gnutls_memset(key.data, 0, key.size);
  gnutls_free(key.data);
  if (r < 0) fail("a certificate can't be created", r);
  CAMLreturn(res);
}

#endif
