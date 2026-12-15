# Spec Delta

## ADDED Requirements

### Requirement: Pictures stored at the same time are all kept
When several pictures, title lookups or logos are stored in the cache at the same time, the integration SHALL keep every one of them, and the cache on disk SHALL stay readable.

#### Scenario: Recordings opened for the first time
- **WHEN** the user opens Recordings in the media browser and the pictures of many recordings are looked up at the same time
- **THEN** the list opens without an error, and after a restart of Home Assistant all those lookups come from the cache

#### Scenario: Two TVs
- **WHEN** two Loewe TVs are configured and both store pictures at the same time
- **THEN** neither request fails

#### Scenario: Cache deleted while pictures are stored
- **WHEN** the user deletes the programme pictures while pictures are being stored
- **THEN** neither the deletion nor the request for the pictures fails

### Requirement: A failed cache write does not fail the request
When the integration cannot write to the cache, it SHALL still show the logo or picture it fetched. It SHALL log one warning until a write succeeds again, and the entries it could not write to the index SHALL be written with the next successful write.

#### Scenario: Disk full
- **WHEN** the disk is full and the media browser shows programmes whose pictures are not in the cache
- **THEN** the pictures are shown, and the log has one warning that the image cache could not be written

#### Scenario: Disk writable again
- **WHEN** a title lookup could not be written to the cache, the disk is writable again and another title is looked up
- **THEN** after a restart of Home Assistant both lookups come from the cache
