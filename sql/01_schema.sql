IF SCHEMA_ID('stg') IS NULL EXEC('CREATE SCHEMA stg');
IF SCHEMA_ID('ref') IS NULL EXEC('CREATE SCHEMA ref');
IF SCHEMA_ID('mart') IS NULL EXEC('CREATE SCHEMA mart');
IF SCHEMA_ID('etl') IS NULL EXEC('CREATE SCHEMA etl');
GO
IF OBJECT_ID('ref.sku') IS NULL
CREATE TABLE ref.sku (
    sku_id   int IDENTITY PRIMARY KEY,
    sku_code varchar(20) NOT NULL UNIQUE,
    brand    nvarchar(50) NOT NULL,
    category nvarchar(50) NOT NULL
);
IF OBJECT_ID('ref.outlet') IS NULL
CREATE TABLE ref.outlet (
    outlet_id   int IDENTITY PRIMARY KEY,
    outlet_code varchar(20) NOT NULL UNIQUE,
    channel     nvarchar(50) NOT NULL,
    region      nvarchar(50) NOT NULL
);
IF OBJECT_ID('etl.load_log') IS NULL
CREATE TABLE etl.load_log (
    load_id       int IDENTITY PRIMARY KEY,
    period        date NOT NULL CHECK (DAY(period) = 1),
    file_name     nvarchar(260) NOT NULL,
    control_value decimal(18,2) NOT NULL,
    loaded_value  decimal(18,2) NULL,
    status        varchar(10) NOT NULL DEFAULT 'started'
                  CHECK (status IN ('started', 'published', 'rejected', 'failed')),
    message       nvarchar(2000) NULL,
    started_at    datetime2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
    finished_at   datetime2(0) NULL
);
IF OBJECT_ID('etl.load_issue') IS NULL
CREATE TABLE etl.load_issue (
    load_id int NOT NULL REFERENCES etl.load_log(load_id),
    row_no  int NULL,
    rule_name varchar(30) NOT NULL,
    detail  nvarchar(200) NULL,
    INDEX ix_load CLUSTERED (load_id, row_no)
);
-- Staging keeps raw text: a bad number must become an issue, not a failed insert.
IF OBJECT_ID('stg.sales') IS NULL
CREATE TABLE stg.sales (
    load_id     int NOT NULL,
    row_no      int NOT NULL,
    period      varchar(20) NULL,
    outlet_code varchar(20) NULL,
    sku_code    varchar(20) NULL,
    units       varchar(30) NULL,
    value       varchar(30) NULL,
    PRIMARY KEY (load_id, row_no)
);
IF OBJECT_ID('mart.sales') IS NULL
CREATE TABLE mart.sales (
    period    date NOT NULL,
    outlet_id int NOT NULL REFERENCES ref.outlet(outlet_id),
    sku_id    int NOT NULL REFERENCES ref.sku(sku_id),
    units     decimal(18,3) NOT NULL,
    value     decimal(18,2) NOT NULL,
    load_id   int NOT NULL REFERENCES etl.load_log(load_id),
    PRIMARY KEY (period, outlet_id, sku_id),
    INDEX ix_sku (sku_id, period) INCLUDE (units, value)
);
GO
