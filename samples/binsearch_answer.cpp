#include <bits/stdc++.h>
using namespace std;
int n,k; vector<long long> a;
bool check(long long x){ long long cnt=0; for(auto v:a) cnt+=v/x; return cnt>=k; }
int main(){ cin>>n>>k; a.resize(n); for(auto&v:a) cin>>v;
  long long lo=1, hi=1e18, ans=0;
  while(lo<=hi){ long long mid=lo+(hi-lo)/2; if(check(mid)){ ans=mid; lo=mid+1;} else hi=mid-1; }
  cout<<ans; }
