SELECT 
    -- 1. データベースサーバーが稼働しているOSの現在日時（タイムゾーン情報付き）
    SYSTIMESTAMP,
    
    -- 2. 上記の現在日時を「UTC（協定世界時）」に変換した日時
    SYSTIMESTAMP AT TIME ZONE 'UTC' AS utc_time,
    
    -- 3. 上記の現在日時を「日本標準時（東京時間）」に変換した日時
    SYSTIMESTAMP AT TIME ZONE 'Asia/Tokyo' AS japan_time
    ，CURRENT_TIMESTAMP
    
FROM dual;
