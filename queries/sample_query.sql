-- Sample query template
-- Use {parameter_name} for parameters
SELECT * 
FROM customers 
WHERE status = '{status}' 
  AND created_date >= '{start_date}'
ORDER BY customer_id
LIMIT {limit};