#!/bin/bash
# ── VoicePay — curl Test Script ───────────────────────────────────────────────
# Tests all 5 endpoints against a running server.
# Usage:
#   chmod +x test_curl.sh
#   ./test_curl.sh                    # uses localhost:8000
#   ./test_curl.sh http://192.168.1.5:8000   # uses a remote server
#
# Requirements: curl, jq (brew install jq / apt install jq)
# You must have a real .wav file at TEST_WAV_PATH.

BASE_URL=${1:-"http://localhost:8000"}
TEST_USER="curl_test_$(date +%s)"

# Use a real WAV file from your project, or generate one:
# python3 -c "
# import wave, struct
# with wave.open('/tmp/test_voice.wav','wb') as w:
#     w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
#     w.writeframes(b'\x00\x00' * 32000)  # 2 seconds silence
# print('Generated /tmp/test_voice.wav')
# "
TEST_WAV=${TEST_WAV_PATH:-"/tmp/test_voice.wav"}

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RESET='\033[0m'

PASS=0
FAIL=0

check() {
    local name=$1
    local expected=$2
    local actual=$3
    if [ "$actual" -eq "$expected" ] 2>/dev/null; then
        echo -e "  ${GREEN}✓ PASS${RESET}  $name  (HTTP $actual)"
        PASS=$((PASS+1))
    else
        echo -e "  ${RED}✗ FAIL${RESET}  $name  (expected HTTP $expected, got HTTP $actual)"
        FAIL=$((FAIL+1))
    fi
}

echo ""
echo -e "${CYAN}VoicePay API — curl Tests${RESET}"
echo -e "Server:  ${BASE_URL}"
echo -e "User:    ${TEST_USER}"
echo -e "WAV:     ${TEST_WAV}"
echo "─────────────────────────────────────────────"

# Ensure test WAV exists
if [ ! -f "$TEST_WAV" ]; then
    echo -e "${YELLOW}Generating silent test WAV at $TEST_WAV…${RESET}"
    python3 -c "
import wave
with wave.open('$TEST_WAV','wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    w.writeframes(b'\x00\x00' * 48000)
print('Done')
    "
fi

echo ""
echo -e "${CYAN}── System ───────────────────────────────────${RESET}"

# Health
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/health")
check "GET /health" 200 "$STATUS"
echo "    Response: $(curl -s $BASE_URL/health | jq -c .)"

# Root
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/")
check "GET /" 200 "$STATUS"

echo ""
echo -e "${CYAN}── Enrollment ───────────────────────────────${RESET}"

# Enroll
ENROLL_RESP=$(curl -s -X POST "$BASE_URL/api/v1/enroll" \
    -F "audio=@$TEST_WAV;type=audio/wav" \
    -F "user_id=$TEST_USER")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_URL/api/v1/enroll" \
    -F "audio=@$TEST_WAV;type=audio/wav" \
    -F "user_id=$TEST_USER")
check "POST /api/v1/enroll" 200 "$STATUS"
echo "    Response: $(echo $ENROLL_RESP | jq -c .)"

# Enrollment status
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/enroll/$TEST_USER/status")
check "GET /api/v1/enroll/{user_id}/status" 200 "$STATUS"

echo ""
echo -e "${CYAN}── Payment ──────────────────────────────────${RESET}"

# Phrase
PHRASE_RESP=$(curl -s "$BASE_URL/api/v1/pay/phrase/en")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/pay/phrase/en")
check "GET /api/v1/pay/phrase/en" 200 "$STATUS"
echo "    Phrase: $(echo $PHRASE_RESP | jq -r .phrase)"

# Pay start
START_RESP=$(curl -s -X POST "$BASE_URL/api/v1/pay/start" \
    -F "audio=@$TEST_WAV;type=audio/wav" \
    -F "user_id=$TEST_USER")
STATUS=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE_URL/api/v1/pay/start" \
    -F "audio=@$TEST_WAV;type=audio/wav" \
    -F "user_id=$TEST_USER")
check "POST /api/v1/pay/start" 200 "$STATUS"
echo "    Lang:    $(echo $START_RESP | jq -r .detected_lang)"
echo "    Intent:  $(echo $START_RESP | jq -c .intent)"
echo "    Phrase:  $(echo $START_RESP | jq -r .phrase)"

SESSION_ID=$(curl -s -X POST "$BASE_URL/api/v1/pay/start" \
    -F "audio=@$TEST_WAV;type=audio/wav" \
    -F "user_id=$TEST_USER" | jq -r .session_id)
echo "    Session: $SESSION_ID"

# Pay confirm
if [ -n "$SESSION_ID" ] && [ "$SESSION_ID" != "null" ]; then
    CONFIRM_RESP=$(curl -s -X POST "$BASE_URL/api/v1/pay/confirm" \
        -F "audio=@$TEST_WAV;type=audio/wav" \
        -F "session_id=$SESSION_ID")
    STATUS=$(echo $CONFIRM_RESP | python3 -c "import sys,json; d=json.load(sys.stdin); print(200 if d.get('success') else 400)" 2>/dev/null || echo "error")
    check "POST /api/v1/pay/confirm" 200 "$STATUS"
    echo "    tx_ref:  $(echo $CONFIRM_RESP | jq -r .tx_ref)"
    echo "    Amount:  ₹$(echo $CONFIRM_RESP | jq -r .amount)"

    TX_REF=$(echo $CONFIRM_RESP | jq -r .tx_ref)
else
    echo -e "  ${RED}✗ SKIP${RESET}  POST /api/v1/pay/confirm  (no session_id from pay/start)"
    FAIL=$((FAIL+1))
fi

# Transactions
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/transactions/$TEST_USER")
check "GET /api/v1/transactions/{user_id}" 200 "$STATUS"
echo "    Count:   $(curl -s $BASE_URL/api/v1/transactions/$TEST_USER | jq .count)"

echo ""
echo "─────────────────────────────────────────────"
echo -e "  ${GREEN}PASS: $PASS${RESET}   ${RED}FAIL: $FAIL${RESET}"
if [ "$FAIL" -eq 0 ]; then
    echo -e "  ${GREEN}All tests passed. Ready for integration.${RESET}"
else
    echo -e "  ${RED}Fix failures before merging to main.${RESET}"
fi
echo ""
