-- sample data

INSERT INTO service VALUES (1, 'Priority', 'overnight',  25.00);
INSERT INTO service VALUES (2, 'Express',  'second day', 15.00);
INSERT INTO service VALUES (3, 'Ground',   'standard',    8.00);

INSERT INTO customer (customerID, name, address, phone, email, passwordHash)
  VALUES (1, 'Alice Johnson', '12 Main St, Storrs CT', '860-555-0101', 'alice@example.com',
          RAWTOHEX(STANDARD_HASH('password123', 'SHA256')));
INSERT INTO customer (customerID, name, address, phone, email, passwordHash)
  VALUES (2, 'Bob Lee', '99 Oak Ave, Hartford CT', '860-555-0102', 'bob@example.com',
          RAWTOHEX(STANDARD_HASH('password123', 'SHA256')));
INSERT INTO customer (customerID, name, address, phone, email, passwordHash)
  VALUES (3, 'Acme Corp', '1 Industrial Way, Boston MA', '617-555-0103', 'acme@example.com',
          RAWTOHEX(STANDARD_HASH('password123', 'SHA256')));

INSERT INTO contract_customer VALUES (3, 1001);

INSERT INTO location VALUES (1);
INSERT INTO location VALUES (2);
INSERT INTO location VALUES (3);

INSERT INTO warehouse (locationID, address, maxPackages)
  VALUES (1, '500 Hub Rd, Windsor Locks CT', 3);
INSERT INTO truck VALUES (2, 'CT-TRK-204');
INSERT INTO plane VALUES (3, 'N747DL');

INSERT INTO employee
  VALUES (1, 'Sam Carter', 'sam@example.com',
          RAWTOHEX(STANDARD_HASH('password123', 'SHA256')), 1);

INSERT INTO invoice (invoiceNumber, billingMonth, amountDue, customerID)
  VALUES (1, DATE '2026-11-01', 340.50, 3);

INSERT INTO package (trackingNumber, packageType, weight, hazardous, customerID, serviceID)
  VALUES (1001, 'box', 4.50, 'N', 1, 2);
INSERT INTO package (trackingNumber, packageType, weight, hazardous, customerID, serviceID)
  VALUES (1002, 'envelope', 0.50, 'N', 3, 1);

INSERT INTO payment (trackingNumber, amount, paymentMethod, cardNumber)
  VALUES (1001, 17.25, 'credit card', '4111111111111111');
INSERT INTO payment (trackingNumber, amount, paymentMethod, invoiceNumber)
  VALUES (1002, 25.25, 'account', 1);

-- One row per INSERT so the capacity trigger can read tracking_event safely
INSERT INTO tracking_event (trackingNumber, eventTime, eventType, signedBy, locationID)
  VALUES (1001, TIMESTAMP '2026-11-30 09:00:00', 'pickup', NULL, 2);
INSERT INTO tracking_event (trackingNumber, eventTime, eventType, signedBy, locationID)
  VALUES (1001, TIMESTAMP '2026-11-30 15:00:00', 'arrival', NULL, 1);
INSERT INTO tracking_event (trackingNumber, eventTime, eventType, signedBy, locationID)
  VALUES (1001, TIMESTAMP '2026-12-01 10:00:00', 'delivered', 'A. Johnson', 2);
INSERT INTO tracking_event (trackingNumber, eventTime, eventType, signedBy, locationID)
  VALUES (1002, TIMESTAMP '2026-12-01 08:00:00', 'pickup', NULL, 2);
INSERT INTO tracking_event (trackingNumber, eventTime, eventType, signedBy, locationID)
  VALUES (1002, TIMESTAMP '2026-12-01 12:00:00', 'arrival', NULL, 1);

COMMIT;