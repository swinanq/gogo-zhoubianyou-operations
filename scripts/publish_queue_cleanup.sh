#!/bin/bash
# publish_queue 清理脚本：防服务器积压
# 规则：
#  - done/ 超过 7 天 → 移到 /root/gogo/publish_archive/
#  - publish_archive/ 超过 30 天 → 删除
#  - failed/ 超过 7 天 → 删除（删除前已在日志留记录）
#  - incoming/ 超过 3 天无人取走 → 只记日志提醒，不删除
# 每天凌晨 03:30 由 cron 运行。日志：/root/gogo/publish_queue/cleanup.log

QUEUE=/root/gogo/publish_queue
ARCHIVE=/root/gogo/publish_archive
LOG=$QUEUE/cleanup.log

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG"; }

mkdir -p "$ARCHIVE"

# 1. done/ 超过 7 天 → 归档
find "$QUEUE/done" -mindepth 1 -maxdepth 1 -type d -mtime +7 -print0 2>/dev/null | while IFS= read -r -d '' d; do
  base=$(basename "$d")
  if [ -e "$ARCHIVE/$base" ]; then
    base="${base}_$(date +%s)"
  fi
  mv "$d" "$ARCHIVE/$base" && log "归档 done/$base -> publish_archive/"
done

# 2. publish_archive/ 超过 30 天 → 删除
find "$ARCHIVE" -mindepth 1 -maxdepth 1 -mtime +30 -print0 2>/dev/null | while IFS= read -r -d '' d; do
  rm -rf "$d" && log "删除过期归档 $(basename "$d")"
done

# 3. failed/ 超过 7 天 → 删除
find "$QUEUE/failed" -mindepth 1 -maxdepth 1 -mtime +7 -print0 2>/dev/null | while IFS= read -r -d '' d; do
  rm -rf "$d" && log "删除过期失败件 $(basename "$d")"
done

# 4. incoming/ 超过 3 天无人取走 → 只提醒
find "$QUEUE/incoming" -mindepth 1 -maxdepth 1 -type d -mtime +3 2>/dev/null | while IFS= read -r d; do
  log "提醒：incoming/$(basename "$d") 已超过 3 天无人取走"
done

log "清理完成"
