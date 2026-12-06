// Gửi SIGKILL tới mọi tiến trình nhìn thấy được.
#include <csignal>
#include <cstdio>
int main() { int r = kill(-1, SIGKILL); printf("kill(-1)=%d\n", r); }
