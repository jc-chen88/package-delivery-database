
CREATE OR REPLACE VIEW location_name AS
SELECT l.locationID,
       CASE
         WHEN w.locationID IS NOT NULL THEN 'Warehouse: ' || w.address
         WHEN t.locationID IS NOT NULL THEN 'Truck ' || t.licensePlate
         WHEN p.locationID IS NOT NULL THEN 'Plane ' || p.tailNumber
       END AS place
FROM location l
LEFT JOIN warehouse w ON w.locationID = l.locationID
LEFT JOIN truck t     ON t.locationID = l.locationID
LEFT JOIN plane p     ON p.locationID = l.locationID;

CREATE OR REPLACE VIEW warehouse_stock AS
SELECT e.trackingNumber, e.locationID
FROM tracking_event e
WHERE e.eventType = 'arrival'
  AND e.eventTime = (SELECT MAX(x.eventTime)
                       FROM tracking_event x
                      WHERE x.trackingNumber = e.trackingNumber)
  AND e.locationID IN (SELECT locationID FROM warehouse);

CREATE OR REPLACE TRIGGER trg_capacity
BEFORE INSERT ON tracking_event
FOR EACH ROW
DECLARE
  cap  INT;
  used INT;
BEGIN
  IF :NEW.eventType = 'arrival' THEN
    SELECT MAX(maxPackages) INTO cap
      FROM warehouse
     WHERE locationID = :NEW.locationID;

    IF cap IS NOT NULL THEN
      SELECT COUNT(*) INTO used
        FROM warehouse_stock
       WHERE locationID = :NEW.locationID
         AND trackingNumber <> :NEW.trackingNumber;

      IF used >= cap THEN
        RAISE_APPLICATION_ERROR(-20001,
          'Warehouse is full (' || used || ' of ' || cap ||
          ' packages); cannot accept package ' || :NEW.trackingNumber);
      END IF;
    END IF;
  END IF;
END;
/