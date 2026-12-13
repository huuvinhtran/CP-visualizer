#include <bits/stdc++.h>
using namespace std;
int main() {
    char buf[16];
    memset(buf, 0xff, sizeof buf);
    strcpy(buf, "xyz");
    char word[8] = "hé";
    unsigned char bytes[3] = {1, 200, 3};
    printf("%s %s %d\n", buf, word, bytes[1]);
}
