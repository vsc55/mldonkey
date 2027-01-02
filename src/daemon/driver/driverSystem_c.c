/* A clock, and the size of the disks. A network disk that does not answer stops
   the thread that asks for it, and not the core.

   The threads are not OCaml threads: they only use their own copy of the names,
   and never the runtime. */

#include "../../../config/config.h"

#include <caml/mlvalues.h>
#include <caml/memory.h>
#include <caml/alloc.h>

/* None of this is tested in Windows: the disks have no answer */
#ifdef __MINGW32__

#include <windows.h>

value ml_system_clock(value unit) { return caml_copy_int64((int64_t) GetTickCount()); }
value ml_system_ticks(value unit) { return Val_int(100); }
value ml_disk_ask(value dir_v) { return Val_int(-1); }
value ml_disk_answer(value n_v) { return caml_copy_string("-"); }

#else

#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

value ml_system_clock(value unit)
{
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t) < 0) return caml_copy_int64(-1);
  return caml_copy_int64((int64_t) t.tv_sec * 1000 + t.tv_nsec / 1000000);
}

value ml_system_ticks(value unit)
{
  long n = sysconf(_SC_CLK_TCK);
  return Val_long(n > 0 ? n : 100);
}

/* The ones that wait for a disk that does not answer stay here */
#define MAX_QUESTIONS 32

typedef struct {
  char *dir; /* NULL: free. Only the core changes it */
  int done;  /* with the mutex locked: the rest is of the core since then */
  char answer[100];
} question;

static question questions[MAX_QUESTIONS];
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;

static void * ask_thread(void *arg)
{
  question *q = arg;
  struct stat st;
  struct statvfs fs;

  if (stat(q->dir, &st) < 0 || statvfs(q->dir, &fs) < 0)
    strcpy(q->answer, "-");
  else {
    unsigned long long block = fs.f_frsize ? fs.f_frsize : fs.f_bsize;
    snprintf(q->answer, sizeof q->answer, "%llu %llu %llu", (unsigned long long) st.st_dev,
      block * fs.f_blocks, block * fs.f_bavail);
  }
  pthread_mutex_lock(&mutex);
  q->done = 1;
  pthread_mutex_unlock(&mutex);
  return NULL;
}

/* the number of the question, or -1 */
value ml_disk_ask(value dir_v)
{
  pthread_t thread;
  pthread_attr_t attr;
  sigset_t all, old;
  int n, failed;

  for (n = 0; n < MAX_QUESTIONS && questions[n].dir != NULL; n++) { ; }
  if (n == MAX_QUESTIONS) return Val_int(-1);
  questions[n].dir = strdup(String_val(dir_v));
  if (questions[n].dir == NULL) return Val_int(-1);
  questions[n].done = 0;

  /* the handlers of the signals are OCaml code: not in this thread */
  sigfillset(&all);
  pthread_sigmask(SIG_SETMASK, &all, &old);
  pthread_attr_init(&attr);
  pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
  failed = pthread_create(&thread, &attr, ask_thread, &questions[n]);
  pthread_attr_destroy(&attr);
  pthread_sigmask(SIG_SETMASK, &old, NULL);

  if (failed) {
    free(questions[n].dir);
    questions[n].dir = NULL;
    return Val_int(-1);
  }
  return Val_int(n);
}

/* "" if there is none yet, "-" if the directory has an error */
value ml_disk_answer(value n_v)
{
  question *q = &questions[Int_val(n_v)];
  int done;
  pthread_mutex_lock(&mutex);
  done = q->done;
  pthread_mutex_unlock(&mutex);
  if (!done) return caml_copy_string("");
  free(q->dir);
  q->dir = NULL;
  return caml_copy_string(q->answer);
}

#endif
