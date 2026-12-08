#!/bin/zsh
# Daily exitexam check on this Mac (site blocks non-Thai IPs, so GitHub runners can't reach it).
# Secrets: ~/.config/social-monitor/env (LINE_TOKEN, LINE_TO) — never committed.
set -e
cd "${0:A:h}"
set -a; source ~/.config/social-monitor/env; set +a
git pull -q --rebase
/usr/bin/python3 exam.py check --daily
/usr/bin/python3 exam.py notify
git add -A exam
git diff --cached --quiet || { git commit -qm "exam: $(date +'%F %H:%M') (local)" && git push -q; }
