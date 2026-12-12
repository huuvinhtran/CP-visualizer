#include <bits/stdc++.h>
using namespace std;
vector<int> prefix_function(const string& s){ int n=s.size(); vector<int> pi(n);
  for(int i=1;i<n;i++){ int j=pi[i-1]; while(j>0&&s[i]!=s[j]) j=pi[j-1]; if(s[i]==s[j]) j++; pi[i]=j;} return pi; }
int main(){ string t,p; cin>>t>>p; auto pi=prefix_function(p+"#"+t); int c=0; for(int x:pi) if(x==(int)p.size()) c++; cout<<c; }
