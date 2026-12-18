-- 1. 检查是否有失效的索引
SELECT index_name, table_name, status 
FROM user_indexes 
WHERE status <> 'VALID';

-- 2. 检查是否有失效的存储过程/触发器等对象
SELECT object_name, object_type, status 
FROM user_objects 
WHERE status <> 'VALID';

SELECT 
    c.file# AS "ファイル番号",
    f.file_name AS "データファイルパス",
    f.tablespace_name AS "表領域名",
    c.block# AS "破損ブロック番号",
    c.blocks AS "破損ブロック数",
    c.corruption_type AS "破損種別",
    e.owner AS "スキーマ名",
    e.segment_name AS "対象オブジェクト名",
    e.segment_type AS "オブジェクト種別",
    e.partition_name AS "パーティション名"
FROM v$database_block_corruption c
LEFT JOIN dba_data_files f
  ON c.file# = f.file_id
LEFT JOIN dba_extents e
  ON c.file# = e.file_id
 AND c.block# BETWEEN e.block_id AND (e.block_id + e.blocks - 1)
ORDER BY c.file#, e.owner, e.segment_name, c.block#;

