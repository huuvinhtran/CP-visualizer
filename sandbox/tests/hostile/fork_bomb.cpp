// Fork bomb cổ điển: không bao giờ tự dừng.
#include <unistd.h>
int main() { for (;;) fork(); }
