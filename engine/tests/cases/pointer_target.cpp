#include <bits/stdc++.h>
using namespace std;
struct Node {
    int val;
    Node* next;
};
int main() {
    Node* head = nullptr;
    for (int i = 1; i <= 2; i++) head = new Node{i, head};
    int arr[3] = {7, 8, 9};
    int* p = arr + 1;
    const char* msg = "hi";
    Node* list[2] = {head, nullptr};
    cout << head->val << *p << msg << (list[1] == nullptr) << "\n";
}
