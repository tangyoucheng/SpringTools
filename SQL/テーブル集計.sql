SELECT 
    t.table_name AS "英文表名",
    c.comments   AS "汉字表名",
    t.num_rows   AS "数据条数",
    t.last_analyzed AS "最近统计时间"
FROM 
    user_tables t
LEFT JOIN 
    user_tab_comments c ON t.table_name = c.table_name
ORDER BY 
    t.num_rows DESC NULLS LAST;
