-- Validates one staged file and replaces its period in the mart.
-- Any issue rejects the whole file and leaves the published data as it was.
CREATE OR ALTER PROCEDURE etl.publish_load
    @load_id int,
    @tolerance_pct decimal(5,2) = 0.10,
    @copy_min_rows int = 50  -- smaller files can match another month by chance
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @period date, @control decimal(18,2), @loaded decimal(18,2);
    SELECT @period = period, @control = control_value
    FROM etl.load_log WHERE load_id = @load_id AND status = 'started';
    IF @period IS NULL THROW 50001, 'Load not found or already finished', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Two files for the same month must be published one after the other.
        DECLARE @resource nvarchar(255) = CONCAT('publish_load:', @period), @lock int;
        EXEC @lock = sp_getapplock @Resource = @resource, @LockMode = 'Exclusive', @LockTimeout = 60000;
        IF @lock < 0 THROW 50002, 'Another load of this period is still running', 1;

        INSERT etl.load_issue (load_id, row_no, rule_name, detail)
        SELECT s.load_id, s.row_no, v.rule_name, v.detail
        FROM stg.sales s
        LEFT JOIN ref.outlet o ON o.outlet_code = s.outlet_code
        LEFT JOIN ref.sku k ON k.sku_code = s.sku_code
        CROSS APPLY (VALUES
            ('unknown_outlet', s.outlet_code, IIF(o.outlet_id IS NULL, 1, 0)),
            ('unknown_sku',    s.sku_code,    IIF(k.sku_id IS NULL, 1, 0)),
            ('wrong_period',   s.period,
                IIF(TRY_CONVERT(date, s.period, 23) = @period, 0, 1)),
            ('bad_units',      s.units,
                IIF(TRY_CONVERT(decimal(18,3), NULLIF(s.units, '')) >= 0, 0, 1)),
            ('bad_value',      s.value,
                IIF(TRY_CONVERT(decimal(18,2), NULLIF(s.value, '')) >= 0, 0, 1))
        ) v(rule_name, detail, failed)
        WHERE s.load_id = @load_id AND v.failed = 1;

        INSERT etl.load_issue (load_id, row_no, rule_name, detail)
        SELECT load_id, row_no, 'duplicate', CONCAT(outlet_code, ' / ', sku_code)
        FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY outlet_code, sku_code ORDER BY row_no) AS n
            FROM stg.sales WHERE load_id = @load_id
        ) d
        WHERE n > 1;

        SELECT @loaded = ISNULL(SUM(TRY_CONVERT(decimal(18,2), NULLIF(value, ''))), 0)
        FROM stg.sales WHERE load_id = @load_id;

        IF ABS(@loaded - @control) > ABS(@control) * @tolerance_pct / 100
            INSERT etl.load_issue (load_id, rule_name, detail)
            VALUES (@load_id, 'control_total',
                    CONCAT('file ', @loaded, ', expected ', @control));

        -- The same figures under a new date: the previous file was sent again.
        DECLARE @rows int = (SELECT COUNT(*) FROM stg.sales WHERE load_id = @load_id);
        IF @rows >= @copy_min_rows
            INSERT etl.load_issue (load_id, rule_name, detail)
            SELECT @load_id, 'copy_of_period', CONVERT(varchar(10), m.period, 23)
            FROM mart.sales m
            JOIN ref.outlet o ON o.outlet_id = m.outlet_id
            JOIN ref.sku k ON k.sku_id = m.sku_id
            LEFT JOIN stg.sales s
              ON s.load_id = @load_id AND s.outlet_code = o.outlet_code AND s.sku_code = k.sku_code
             AND TRY_CONVERT(decimal(18,3), NULLIF(s.units, '')) = m.units
             AND TRY_CONVERT(decimal(18,2), NULLIF(s.value, '')) = m.value
            WHERE m.period <> @period
            GROUP BY m.period
            HAVING COUNT(*) = @rows AND COUNT(s.row_no) = @rows;

        IF EXISTS (SELECT 1 FROM etl.load_issue WHERE load_id = @load_id)
        BEGIN
            UPDATE etl.load_log
            SET status = 'rejected', loaded_value = @loaded, finished_at = SYSUTCDATETIME()
            WHERE load_id = @load_id;
            COMMIT;
            RETURN;
        END;

        DELETE mart.sales WHERE period = @period;

        INSERT mart.sales (period, outlet_id, sku_id, units, value, load_id)
        SELECT @period, o.outlet_id, k.sku_id,
               CONVERT(decimal(18,3), s.units), CONVERT(decimal(18,2), s.value), @load_id
        FROM stg.sales s
        JOIN ref.outlet o ON o.outlet_code = s.outlet_code
        JOIN ref.sku k ON k.sku_code = s.sku_code
        WHERE s.load_id = @load_id;

        UPDATE etl.load_log
        SET status = 'published', loaded_value = @loaded, finished_at = SYSUTCDATETIME()
        WHERE load_id = @load_id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK;
        UPDATE etl.load_log
        SET status = 'failed', message = ERROR_MESSAGE(), finished_at = SYSUTCDATETIME()
        WHERE load_id = @load_id;
        THROW;
    END CATCH;
END;
GO
CREATE OR ALTER VIEW mart.v_category_sales AS
SELECT s.period, o.outlet_code, k.category, k.subcategory,
       SUM(s.units) AS units, SUM(s.value) AS value,
       CAST(SUM(s.value) / NULLIF(SUM(s.units), 0) AS decimal(18,2)) AS avg_price
FROM mart.sales s
JOIN ref.outlet o ON o.outlet_id = s.outlet_id
JOIN ref.sku k ON k.sku_id = s.sku_id
GROUP BY s.period, o.outlet_code, k.category, k.subcategory;
GO
