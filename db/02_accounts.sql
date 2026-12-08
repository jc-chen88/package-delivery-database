CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE customer ADD email VARCHAR(100) NOT NULL UNIQUE;
ALTER TABLE customer ADD passwordHash VARCHAR(255) NOT NULL;
ALTER TABLE warehouse ADD maxPackages INT NOT NULL DEFAULT 100 CHECK (maxPackages > 0);

CREATE TABLE employee (
  employeeID   INT PRIMARY KEY,
  name         VARCHAR(100) NOT NULL,
  email        VARCHAR(100) NOT NULL UNIQUE,
  passwordHash VARCHAR(255) NOT NULL,
  locationID   INT NOT NULL REFERENCES warehouse(locationID)
);