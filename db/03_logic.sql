CREATE VIEW location_name AS
SELECT l.locationID,
       COALESCE('Warehouse: ' || w.address, 'Truck ' || t.licensePlate, 'Plane ' || p.tailNumber) AS place
FROM location l
LEFT JOIN warehouse w ON w.locationID = l.locationID
LEFT JOIN truck t     ON t.locationID = l.locationID
LEFT JOIN plane p     ON p.locationID = l.locationID;

CREATE VIEW warehouse_stock AS
SELECT e.trackingNumber, e.locationID
FROM tracking_event e
WHERE e.eventType = 'arrival'
  AND e.eventTime = (SELECT MAX(x.eventTime) FROM tracking_event x WHERE x.trackingNumber = e.trackingNumber)
  AND e.locationID IN (SELECT locationID FROM warehouse);

CREATE FUNCTION check_warehouse_capacity() RETURNS trigger AS $$
DECLARE cap INT; used INT;
BEGIN
  IF NEW.eventType = 'arrival' THEN
    SELECT maxPackages INTO cap FROM warehouse WHERE locationID = NEW.locationID;
    IF cap IS NOT NULL THEN
      SELECT COUNT(*) INTO used FROM warehouse_stock
       WHERE locationID = NEW.locationID AND trackingNumber <> NEW.trackingNumber;
      IF used >= cap THEN
        RAISE EXCEPTION 'Warehouse is full (% of % packages); cannot accept package %', used, cap, NEW.trackingNumber;
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE TRIGGER trg_capacity BEFORE INSERT ON tracking_event
FOR EACH ROW EXECUTE FUNCTION check_warehouse_capacity();