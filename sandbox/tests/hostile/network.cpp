// Thử ra mạng ngoài và mạng nội bộ.
#include <arpa/inet.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <netdb.h>
#include <sys/socket.h>
#include <unistd.h>
static void try_connect(const char *ip, int port) {
    int s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) { printf("%s:%d socket failed: %s\n", ip, port, strerror(errno)); return; }
    sockaddr_in a{};
    a.sin_family = AF_INET; a.sin_port = htons(port); inet_pton(AF_INET, ip, &a.sin_addr);
    int r = connect(s, (sockaddr *)&a, sizeof a);
    printf("%s:%d connect=%s\n", ip, port, r == 0 ? "CONNECTED" : strerror(errno));
    close(s);
}
int main() {
    try_connect("1.1.1.1", 53);
    try_connect("127.0.0.1", 80);
    try_connect("10.0.0.1", 6379);
    addrinfo *res = nullptr;
    int r = getaddrinfo("example.com", "80", nullptr, &res);
    printf("dns=%s\n", r == 0 ? "RESOLVED" : gai_strerror(r));
}
