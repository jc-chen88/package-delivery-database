-- Human-readable name for any location (warehouse, truck or plane)
CREATE VIEW location_name AS
SELECT l.locationID,
       COALESCE('Warehouse: ' || w.address,
                'Truck ' || t.licensePlate,
                'Plane ' || p.tailNumber) AS place
FROM location l
LEFT JOIN warehouse w ON w.locationID = l.locationID
LEFT JOIN truck t     ON t.locationID = l.locationID
LEFT JOIN plane p     ON p.locationID = l.locationID;
