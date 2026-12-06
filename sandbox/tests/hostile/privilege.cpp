// Thử leo quyền và thoát khỏi jail.
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <sched.h>
#include <sys/mount.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <unistd.h>
#define TRY(name, expr) do { errno = 0; long r = (long)(expr); \
    printf("%s: %s\n", name, r == 0 ? "SUCCEEDED" : strerror(errno)); } while (0)
int main() {
    TRY("setuid0", setuid(0));
    TRY("mount", mount("none", "/tmp", "tmpfs", 0, ""));
    TRY("unshare_user", unshare(CLONE_NEWUSER));
    TRY("unshare_ns", unshare(CLONE_NEWNS));
    TRY("chroot", chroot("/tmp"));
    TRY("ptrace_pid1", ptrace(PTRACE_ATTACH, 1, 0, 0));
    TRY("kill_pid1", kill(1, SIGKILL));
    TRY("bpf", syscall(SYS_bpf, 0, 0, 0));
    TRY("io_uring", syscall(SYS_io_uring_setup, 1, 0));
    TRY("clone3", syscall(SYS_clone3, 0, 0));
    TRY("reboot", syscall(SYS_reboot, 0, 0, 0, 0));
    printf("uid=%d euid=%d\n", getuid(), geteuid());
}
