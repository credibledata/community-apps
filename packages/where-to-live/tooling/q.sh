#!/usr/bin/env bash
# Run one Malloy query against the local Publisher (tooling/serve.sh) and print the rows as JSON.
#   tooling/q.sh 'run: county -> profile + { where: fips = "48453" }'
#   GIVENS='{"SUMMER_HIGH_F":80}' tooling/q.sh 'run: match -> top_matches'
#   MODEL=index.malloy PORT=4331 are the defaults.
set -euo pipefail
PORT="${PORT:-4331}"
MODEL="${MODEL:-index.malloy}"
Q="$1"
BODY=$(node -e 'const [q,g]=process.argv.slice(1);const b={compactJson:true,query:q};if(g)b.givens=JSON.parse(g);process.stdout.write(JSON.stringify(b))' "$Q" "${GIVENS:-}")
curl -sS -X POST -H 'content-type: application/json' --data "$BODY" \
  "http://localhost:$PORT/api/v0/environments/community-apps/packages/where-to-live/models/$MODEL/query" |
  node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{let j;try{j=JSON.parse(s)}catch{console.log(s);process.exit(1)}
    if(j.result===undefined){console.log(JSON.stringify(j,null,1).slice(0,3000));process.exit(1)}
    let r=typeof j.result==="string"?JSON.parse(j.result):j.result; const rows=Array.isArray(r)?r:(r.data?.array_value?r:r);
    console.log(JSON.stringify(rows,null,0).replace(/\},\{/g,"},\n{"))})'
