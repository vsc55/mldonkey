/* Copy files in a thread: the destination can be a slow disk or a network
   directory, and the core must not wait for it.

   The thread is not an OCaml thread: it only uses its own copy of the names,
   and never the runtime. */

#include "../../../config/config.h"

#include <caml/mlvalues.h>
#include <caml/memory.h>
#include <caml/alloc.h>

/* On Windows the system copies the file by itself when it is renamed */
#ifdef __MINGW32__

value ml_copy_start(value names_v, value count_v) { return Val_false; }
value ml_copy_done(value unit) { return Val_true; }
value ml_copy_error(value unit) { return caml_copy_string("not implemented"); }
value ml_copy_cancel(value unit) { return Val_unit; }

#else

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define COPY_BUFFER_LEN (256 * 1024)

/* Of the thread while it runs: source, destination, source..., each one ended
   by a zero */
static char *job_names;
static int job_count;
static char job_buffer[COPY_BUFFER_LEN];

/* With the mutex locked. Never for long: the core waits for it */
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static int job_running = 0;
static int job_cancelled = 0;
static int job_error = 0;

static int is_cancelled(void)
{
  int cancelled;
  pthread_mutex_lock(&mutex);
  cancelled = job_cancelled;
  pthread_mutex_unlock(&mutex);
  return cancelled;
}

static int copy_data(int in, int out)
{
  struct stat st;
  off_t total = 0;

  if (fstat(in, &st) < 0) return errno;
  while (1) {
    ssize_t nread, pos = 0;
    if (is_cancelled()) return ECANCELED;
    nread = read(in, job_buffer, COPY_BUFFER_LEN);
    if (nread < 0 && errno == EINTR) continue;
    if (nread < 0) return errno;
    if (nread == 0) break;
    while (pos < nread) {
      ssize_t nwritten = write(out, job_buffer + pos, nread - pos);
      if (nwritten < 0 && errno == EINTR) continue;
      if (nwritten < 0) return errno;
      pos += nwritten;
    }
    total += nread;
  }
  /* the original is removed after this: it must be complete, and in the disk */
  if (total != st.st_size) return EIO;
  /* not in all the file systems */
  if (fchown(out, st.st_uid, st.st_gid) < 0) { ; }
  if (fchmod(out, st.st_mode & 07777) < 0) { ; }
  if (fsync(out) < 0 && errno != EINVAL) return errno;
  return 0;
}

static int copy_file(const char *from, const char *to)
{
  int in, out, error;

  in = open(from, O_RDONLY);
  if (in < 0) return errno;
  /* the directory is new and only of the core */
  out = open(to, O_WRONLY | O_CREAT | O_EXCL, 0600);
  if (out < 0) {
    error = errno;
    close(in);
    return error;
  }
  error = copy_data(in, out);
  close(in);
  /* a network file system can tell here that the disk is full */
  if (close(out) < 0 && !error) error = errno;
  return error;
}

static void * copy_thread(void *arg)
{
  const char *name = job_names;
  int i, error = 0;

  for (i = 0; i < job_count && !error; i++) {
    const char *from = name;
    const char *to = from + strlen(from) + 1;
    name = to + strlen(to) + 1;
    error = is_cancelled() ? ECANCELED : copy_file(from, to);
  }

  pthread_mutex_lock(&mutex);
  free(job_names);
  job_names = NULL;
  job_error = error;
  job_running = 0;
  pthread_mutex_unlock(&mutex);
  return NULL;
}

/* names: source, destination, source..., each one ended by a zero. count: how
   many files. False if it can't start */
value ml_copy_start(value names_v, value count_v)
{
  size_t len = caml_string_length(names_v);
  pthread_t thread;
  pthread_attr_t attr;
  sigset_t all, old;
  int running, failed;

  pthread_mutex_lock(&mutex);
  running = job_running;
  pthread_mutex_unlock(&mutex);
  if (running) return Val_false;

  job_names = malloc(len + 1);
  if (job_names == NULL) return Val_false;
  memcpy(job_names, String_val(names_v), len);
  job_names[len] = 0;
  job_count = Int_val(count_v);
  job_cancelled = 0;
  job_error = 0;
  job_running = 1;

  /* the handlers of the signals are OCaml code: not in this thread */
  sigfillset(&all);
  pthread_sigmask(SIG_SETMASK, &all, &old);
  pthread_attr_init(&attr);
  pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
  failed = pthread_create(&thread, &attr, copy_thread, NULL);
  pthread_attr_destroy(&attr);
  pthread_sigmask(SIG_SETMASK, &old, NULL);

  if (failed) {
    free(job_names);
    job_names = NULL;
    job_running = 0;
    return Val_false;
  }
  return Val_true;
}

value ml_copy_done(value unit)
{
  int running;
  pthread_mutex_lock(&mutex);
  running = job_running;
  pthread_mutex_unlock(&mutex);
  return Val_bool(!running);
}

/* of the last copy, when it is done: "" if it is complete */
value ml_copy_error(value unit)
{
  int error;
  pthread_mutex_lock(&mutex);
  error = job_error;
  pthread_mutex_unlock(&mutex);
  return caml_copy_string(error ? strerror(error) : "");
}

value ml_copy_cancel(value unit)
{
  pthread_mutex_lock(&mutex);
  job_cancelled = 1;
  pthread_mutex_unlock(&mutex);
  return Val_unit;
}

#endif
