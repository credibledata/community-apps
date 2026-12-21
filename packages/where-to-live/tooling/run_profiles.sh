#!/usr/bin/env bash
# Run each reader profile in tooling/profiles.json through `match -> top_matches` on the local Publisher and print the
# top 10 with each weighted factor's fit. Usage: tooling/run_profiles.sh [profile-name]
set -euo pipefail
cd "$(dirname "$0")/.."
for name in $(node -e 'console.log(Object.keys(require("./tooling/profiles.json")).join(" "))'); do
  [ -n "${1:-}" ] && [ "$1" != "$name" ] && continue
  g=$(node -e 'const p=require("./tooling/profiles.json")[process.argv[1]];console.log(JSON.stringify(p.givens))' "$name")
  echo "## $name"
  node -e 'console.log(require("./tooling/profiles.json")[process.argv[1]].about)' "$name"
  GIVENS="$g" tooling/q.sh 'run: match -> top_matches + { limit: 10 }' | node -e '
    const g=JSON.parse(process.argv[1]); let s="";
    const w=(k)=>{const m={summer:"W_SUMMER",winter:"W_WINTER",snow:"W_SNOW",muggy:"W_MUGGY",future_heat:"W_FUTURE_HEAT",housing:"W_HOUSING",property_tax:"W_PROPERTY_TAX",place:"W_PLACE",crowd:"W_CROWD",growth:"W_GROWTH",risk:"W_RISK",air:"W_AIR",doctors:"W_DOCTORS",broadband:"W_BROADBAND",commute:"W_COMMUTE",park:"W_PARK",airport:"W_AIRPORT",places:"W_PLACES"}[k]; return g[m]};
    process.stdin.on("data",d=>s+=d).on("end",()=>{let i=0; for(const r of JSON.parse(s)){
      const f=Object.entries(r).filter(([k])=>k.endsWith("_fit")).map(([k,v])=>[k.replace("_fit",""),v]).filter(([k])=>w(k)===undefined||w(k)>0).map(([k,v])=>k+"="+(v==null?"-":Math.round(v))).join(" ");
      console.log(String(++i).padStart(2), r.county_label.padEnd(32), r.place_type.padEnd(21), "rank", r.ranking_score.toFixed(1), "score", r.match_score.toFixed(1), "cov", r.coverage.toFixed(2), "|", f)}})' "$g"
  echo
done
