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

#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <signal.h>
#include <sys/time.h>

#include "../../../config/config.h"
#include "../../utils/lib/os_stubs.h"

#include <caml/mlvalues.h>
#include <caml/fail.h>
#include <caml/alloc.h>
#include <caml/signals.h>

#define METHOD_MD4      Val_int(0)
#define METHOD_MD5      Val_int(1)
#define METHOD_SHA1     Val_int(2)
#define METHOD_TIGER     Val_int(3)
#define METHOD_SHA256   Val_int(4)

#define JOB_BEGIN_POS   1
#define JOB_LEN         2
#define JOB_METHOD      3
#define JOB_RESULT      4
#define JOB_HANDLER     5
#define JOB_ERROR       6

#include "../../utils/lib/md4.h"
#include "../../utils/lib/md5.h"
#include "../../utils/lib/sha1_c.h"
#include "../../utils/lib/tiger.h"
#include "../../utils/lib/sha256_c.h"



/* Use a different buffer to avoid sharing it between the two threads !! */
static unsigned char local_hash_buffer[HASH_BUFFER_LEN];



/* The hashing thread is not an OCaml thread: it must not raise exceptions
   nor enter the runtime, as os_read/os_lseek do on errors (and os_read
   always on Windows). These return -1 on errors instead: the hash is then
   wrong, and the data is checked or downloaded again. */
#ifdef __MINGW32__
static ssize_t hasher_read(OS_FD fd, char *buf, size_t len)
{
  DWORD numread;
  if (! ReadFile(fd, buf, len, &numread, NULL)) return -1;
  return numread;
}

static int hasher_lseek(OS_FD fd, OFF_T pos)
{
  LONG high = (LONG) (pos >> 32);
  DWORD ret = SetFilePointer(fd, (LONG) pos, &high, FILE_BEGIN);
  if (ret == INVALID_SET_FILE_POINTER && GetLastError() != NO_ERROR) return -1;
  return 0;
}
#else
#include <unistd.h>

static ssize_t hasher_read(OS_FD fd, char *buf, size_t len)
{
  return read(fd, buf, len);
}

static int hasher_lseek(OS_FD fd, OFF_T pos)
{
  return lseek(fd, pos, SEEK_SET) < 0 ? -1 : 0;
}
#endif

#define COMPLETE_HASH(HASH_NAME,HASH_CONTEXT,HASH_INIT,HASH_APPEND,HASH_FINISH) \
static void HASH_NAME##_unsafe64_fd_direct (OS_FD fd, OFF_T pos, OFF_T len, \
  unsigned char *digest) \
{ \
  HASH_CONTEXT context; \
  ssize_t nread; \
 \
  HASH_INIT (&context); \
  if (hasher_lseek(fd, pos) < 0) len = 0; \
 \
  while (len>0){ \
    size_t max_nread = HASH_BUFFER_LEN > len ? len : HASH_BUFFER_LEN; \
 \
    nread = hasher_read (fd, (char *) local_hash_buffer, max_nread); \
 \
    /* error or end of file: the hash will be wrong */ \
    if(nread <= 0){ \
      HASH_FINISH (&context, digest); \
 \
      return; \
    } \
 \
    HASH_APPEND (&context, local_hash_buffer, nread); \
    len -= nread; \
  } \
  HASH_FINISH (&context, digest); \
}

COMPLETE_HASH(sha1,SHA1_CTX,sha1_begin,sha1_hash, sha1_end)
COMPLETE_HASH(md5,md5_state_t,md5_init,md5_append,md5_finish)
COMPLETE_HASH(md4,MD4_CTX,MD4Init,MD4Update,md4_finish)

/* One part of a file. The state is before and after it in the result: after an
   error, or if the file is shorter, it has less bytes than it should */
static void sha256_fd_part(OS_FD fd, OFF_T pos, OFF_T len, char *state)
{
  sha256_ctx context;

  memcpy(&context, state, sizeof(context));
  if (hasher_lseek(fd, pos) < 0) return;
  while (len > 0) {
    ssize_t nread = hasher_read(fd, (char *) local_hash_buffer,
      HASH_BUFFER_LEN > len ? len : HASH_BUFFER_LEN);
    if (nread <= 0) break;
    sha256_add(&context, local_hash_buffer, nread);
    len -= nread;
  }
  memcpy(state, &context, sizeof(context));
}

static void tiger_tree_fd(OS_FD fd, OFF_T len, OFF_T pos, 
  OFF_T block_size, char *digest)
{
  static char tiger_buffer[BLOCK_SIZE+1];

  if(block_size == BLOCK_SIZE){
    size_t length = (len - pos > BLOCK_SIZE) ? BLOCK_SIZE : len - pos;
    char *s = tiger_buffer+1;
    size_t toread = length;
    char *curs = s;

      while (toread>0){
      size_t max_nread = toread;
/* HASH_BUFFER_LEN > toread ? toread : HASH_BUFFER_LEN; */

      ssize_t nread = hasher_read (fd, curs, max_nread);

      /* error or end of file: hash zeros instead, the hash will be wrong */
      if(nread <= 0) {
        memset(curs, 0, toread);
        break;
      }
      curs += nread;
      toread -= nread;
    }

    tiger_hash(0, s, length, digest);
  } else {    
    if(pos+block_size/2 >=len){
      tiger_tree_fd(fd, len, pos, block_size/2, digest);
    } else {
      char digests_prefixed[1+DIGEST_LEN * 2];
      char *digests = digests_prefixed+1;
      tiger_tree_fd(fd, len, pos, block_size/2, digests);
      tiger_tree_fd(fd, len, pos+block_size/2, block_size/2, digests+DIGEST_LEN);
      tiger_hash(1,digests, 2*DIGEST_LEN, digest);
    }
  }
}

/* Written with the mutex locked */
static int volatile  job_done = 1;

/* We use these variables for thread communication */
static char volatile job_result[sizeof(sha256_ctx) > 64 ? sizeof(sha256_ctx) : 64];
static OS_FD volatile  job_fd = 0;
static OFF_T volatile job_begin_pos = 0;
static OFF_T volatile job_len = 0; /* a long has only 32 bits on some systems */
static int volatile job_method = 0;

static int thread_started = 0;

static pthread_t pthread;
static pthread_cond_t cond = PTHREAD_COND_INITIALIZER;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;

static char *p_job_result = (char *)job_result;

value ml_job_done(value job_v)
{
  int done;

  /* The thread keeps the mutex while it works: don't wait for it. Taking the
     mutex makes sure that the result written before job_done is seen. */
  if(pthread_mutex_trylock(&mutex)) return Val_false;
  done = job_done;
  pthread_mutex_unlock(&mutex);

  if(done){
    value result_v = Field(job_v, JOB_RESULT);
    char *result = String_val(result_v);
    size_t result_len = string_length(result_v);

    if (result_len > sizeof(job_result)) result_len = sizeof(job_result);

/*    printf("job len done: %d\n", result_len);     */
    memcpy(result, p_job_result, result_len);
    return Val_true;
  }

  return Val_false;
}

static void * hasher_thread(void * arg)
{
  struct timeval now;
  struct timespec timeout;

#if !defined(PTW32_STATIC_LIB) 
  sigset_t mask;

  /* Block all signals so that we don't try to execute a Caml signal handler */
  sigfillset(&mask);
  pthread_sigmask(SIG_BLOCK, &mask, NULL);
  
  nice(19);
#endif
  
  pthread_mutex_lock(&mutex);
  
  while(1){
    gettimeofday(&now, NULL);
    timeout.tv_sec = now.tv_sec + 10;
    timeout.tv_nsec = now.tv_usec * 1000;

/*    fprintf(stderr,"waiting for next job\n");  */
    pthread_cond_timedwait(&cond, &mutex, &timeout);
    
    if(!job_done) {

/*      fprintf(stderr,"job started\n");   */
      
      OFF_T bsize;
      switch(job_method) {
      case METHOD_MD4:
        md4_unsafe64_fd_direct(job_fd, job_begin_pos, job_len, p_job_result);
      break;

      case METHOD_MD5:
        md5_unsafe64_fd_direct(job_fd, job_begin_pos, job_len, p_job_result);
      break;

      case METHOD_SHA1:
        sha1_unsafe64_fd_direct(job_fd, job_begin_pos, job_len, p_job_result);
      break;

      case METHOD_TIGER:
        bsize = tiger_block_size(job_len);
        hasher_lseek(job_fd, job_begin_pos);
        tiger_tree_fd(job_fd, job_len, 0, bsize, p_job_result);
      break;

      case METHOD_SHA256:
        sha256_fd_part(job_fd, job_begin_pos, job_len, p_job_result);
      break;

      default:
      printf("commonHasher_c.c: method not implemented\n");
      exit(2);
      }
      /*        fprintf(stderr,"job finished\n");  */
      job_done = 1;
    }
  }
  
  return NULL;
}

value ml_job_start(value job_v, value fd_v)
{
  // job_fd = Int_val(fd_v);
	job_fd = Fd_val(fd_v);
  job_begin_pos = Int64_val(Field(job_v, JOB_BEGIN_POS));
  job_len = Int64_val(Field(job_v, JOB_LEN));
  if (job_len < 0) job_len = 0; /* the hash will be wrong */
  job_method = Field(job_v, JOB_METHOD);
  /* it continues from here. The thread has no job now: it doesn't use this */
  if (job_method == METHOD_SHA256)
    memcpy(p_job_result, String_val(Field(job_v, JOB_RESULT)), sizeof(sha256_ctx));

/*  fprintf(stderr,"ml_job_start\n"); */

  if(!thread_started){
    int retcode;

    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);

    thread_started = 1;
    retcode = pthread_create(&pthread, &attr, hasher_thread, NULL);

    if(retcode){
      perror("Error while starting Hashing thread");
      exit(2);
    }
  }

  enter_blocking_section();
  pthread_mutex_lock(&mutex);
/*  printf("Starting job\n"); */
  job_done = 0; /* Thread can run ... */
  pthread_cond_signal(&cond);  
  pthread_mutex_unlock(&mutex);
  leave_blocking_section ();

  return Val_unit;
}

