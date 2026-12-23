#!/bin/bash
export ZK_HERE=$HOME/mnt/bridge; PY=$HOME/.local/share/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3.12
cd $HOME/mnt/Desktop/unique_v1/lastfight; T=$1; M=$2; O=$3; shift 3
L=(); for d in "$@"; do [ -s q24_${T}_${M}_$d.json ] || L+=($d); done
G=("" "" "" ""); i=0; for d in "${L[@]}"; do G[$((i%4))]+="$d "; i=$((i+1)); done
for i in 0 1 2 3; do [ -n "${G[$i]}" ] && OFF="$O" timeout 172 $PY q24run.py $M $T ${G[$i]} >> q24_${T}_${M}_p.log 2>&1 & done; wait
