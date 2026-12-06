// Không tốn CPU nhưng không bao giờ kết thúc.
#include <unistd.h>
int main() { for (;;) sleep(100); }
