CREATE TABLE customer (
  customerID INT PRIMARY KEY,
  name       VARCHAR(100) NOT NULL,
  address    VARCHAR(200),
  phone      VARCHAR(20)
);

CREATE TABLE invoice (
  invoiceNumber INT PRIMARY KEY,
  billingMonth  DATE NOT NULL,
  amountDue     DECIMAL(10,2) NOT NULL
);

CREATE TABLE service (
  serviceID     INT PRIMARY KEY,
  name          VARCHAR(50) NOT NULL,
  deliverySpeed VARCHAR(20) NOT NULL
                CHECK (deliverySpeed IN ('overnight', 'second day', 'standard')),
  baseRate      DECIMAL(10,2) NOT NULL
);

CREATE TABLE package (
  trackingNumber INT PRIMARY KEY,
  packageType    VARCHAR(30) NOT NULL,
  weight         DECIMAL(8,2) NOT NULL,
  hazardous      CHAR(1) DEFAULT 'N' NOT NULL CHECK (hazardous IN ('Y', 'N'))
);

CREATE TABLE location (
  locationID INT PRIMARY KEY
);

CREATE TABLE payment (
  trackingNumber INT PRIMARY KEY,
  amount         DECIMAL(10,2) NOT NULL,
  paymentMethod  VARCHAR(20) NOT NULL
                 CHECK (paymentMethod IN ('account', 'credit card', 'prepaid')),
  cardNumber     VARCHAR(19),
  CHECK ((paymentMethod = 'credit card' AND cardNumber IS NOT NULL)
      OR (paymentMethod <> 'credit card' AND cardNumber IS NULL)),
  FOREIGN KEY (trackingNumber) REFERENCES package(trackingNumber) ON DELETE CASCADE
);

CREATE TABLE customs_declaration (
  trackingNumber INT PRIMARY KEY,
  contents       VARCHAR(500) NOT NULL,
  declaredValue  DECIMAL(12,2) NOT NULL,
  FOREIGN KEY (trackingNumber) REFERENCES package(trackingNumber) ON DELETE CASCADE
);

CREATE TABLE tracking_event (
  trackingNumber INT,
  eventTime      TIMESTAMP,
  eventType      VARCHAR(20) NOT NULL
                 CHECK (eventType IN ('pickup', 'drop_off', 'arrival', 'departure', 'delivered')),
  signedBy       VARCHAR(100),
  PRIMARY KEY (trackingNumber, eventTime),
  CHECK (signedBy IS NULL OR eventType = 'delivered'),
  FOREIGN KEY (trackingNumber) REFERENCES package(trackingNumber) ON DELETE CASCADE
);

CREATE TABLE contract_customer (
  customerID    INT PRIMARY KEY,
  accountNumber INT NOT NULL UNIQUE,
  FOREIGN KEY (customerID) REFERENCES customer(customerID) ON DELETE CASCADE
);

CREATE TABLE truck (
  locationID   INT PRIMARY KEY,
  licensePlate VARCHAR(15) NOT NULL,
  FOREIGN KEY (locationID) REFERENCES location(locationID) ON DELETE CASCADE
);

CREATE TABLE plane (
  locationID INT PRIMARY KEY,
  tailNumber VARCHAR(15) NOT NULL,
  FOREIGN KEY (locationID) REFERENCES location(locationID) ON DELETE CASCADE
);

CREATE TABLE warehouse (
  locationID INT PRIMARY KEY,
  address    VARCHAR(200) NOT NULL,
  FOREIGN KEY (locationID) REFERENCES location(locationID) ON DELETE CASCADE
);

ALTER TABLE package ADD customerID INT NOT NULL;
ALTER TABLE package ADD CONSTRAINT fk_package_customer
  FOREIGN KEY (customerID) REFERENCES customer(customerID);

ALTER TABLE package ADD serviceID INT NOT NULL;
ALTER TABLE package ADD CONSTRAINT fk_package_service
  FOREIGN KEY (serviceID) REFERENCES service(serviceID);

ALTER TABLE tracking_event ADD locationID INT NOT NULL;
ALTER TABLE tracking_event ADD CONSTRAINT fk_event_location
  FOREIGN KEY (locationID) REFERENCES location(locationID);

ALTER TABLE invoice ADD customerID INT NOT NULL;
ALTER TABLE invoice ADD CONSTRAINT fk_invoice_contract
  FOREIGN KEY (customerID) REFERENCES contract_customer(customerID);

ALTER TABLE payment ADD invoiceNumber INT;
ALTER TABLE payment ADD CONSTRAINT fk_payment_invoice
  FOREIGN KEY (invoiceNumber) REFERENCES invoice(invoiceNumber);
ALTER TABLE payment ADD CONSTRAINT ck_payment_invoice
  CHECK (invoiceNumber IS NULL OR paymentMethod = 'account');
