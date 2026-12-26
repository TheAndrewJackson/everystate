// Linux x86-64 CPU sampler for single-worker native runs. Use with profile.py.
// The handler writes the interrupted PC only. Keep unwinding and allocation
// out of the signal handler, even if we interrupt malloc.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <link.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/time.h>
#include <ucontext.h>
#include <unistd.h>

static int output;

static int record_base(struct dl_phdr_info *module, size_t size, void *unused) {
    (void)size;
    (void)unused;
    uint64_t base = module->dlpi_addr;
    if (write(output, &base, sizeof(base)) != sizeof(base)) _exit(125);
    return 1;
}

static void tick(int number, siginfo_t *info, void *context) {
    (void)number;
    (void)info;
    int saved = errno;
    uint64_t pc = ((ucontext_t *)context)->uc_mcontext.gregs[REG_RIP];
    if (write(output, &pc, sizeof(pc)) != sizeof(pc)) _exit(125);
    errno = saved;
}

__attribute__((constructor))
static void sample(void) {
    const char *value = getenv("SAMPLE_FD");
    if (!value) return;
    output = atoi(value);
    if (output < 3 || fcntl(output, F_SETFD, FD_CLOEXEC) < 0) _exit(125);
    unsetenv("SAMPLE_FD");
    unsetenv("LD_PRELOAD");
    dl_iterate_phdr(record_base, NULL);
    struct sigaction action = {.sa_sigaction = tick, .sa_flags = SA_SIGINFO | SA_RESTART};
    sigemptyset(&action.sa_mask);
    struct itimerval interval = {{0, 1000}, {0, 1000}};
    if (sigaction(SIGPROF, &action, NULL) || setitimer(ITIMER_PROF, &interval, NULL)) _exit(125);
}
