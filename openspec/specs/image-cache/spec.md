# image-cache Specification

## Purpose
Keep channel logos and programme pictures on Home Assistant's disk, so each is fetched online only once and is available after a restart; let the user clear each part or turn the cache off.

## Requirements

### Requirement: Cache location and contents
The integration SHALL keep its cache in Home Assistant's cache folder, `/config/.cache/loewe`, which Home Assistant leaves out of backups: logo folder listings, logos and logo tiles under `logos`, and title lookups and programme pictures under `artwork`. Programme pictures SHALL be stored per picture, so the episodes of one series share one file.

#### Scenario: After a restart
- **WHEN** Home Assistant restarts and the user opens a list that was shown before
- **THEN** its logos and programme pictures come from the cache without network requests

#### Scenario: Episodes of one series
- **WHEN** two episode titles of one series lead to the same picture
- **THEN** the picture is stored once

### Requirement: Online only when missing
The integration SHALL fetch a logo, a logo listing or a programme picture online only when it is not in the cache. A logo folder listing SHALL be read again after 30 days, to pick up new logos; when that fails, the old listing SHALL be used. A title without a picture SHALL be looked up again after 7 days.

#### Scenario: Title without a picture
- **WHEN** a title had no picture and is shown again within 7 days
- **THEN** no source is asked

#### Scenario: Old logo listing
- **WHEN** the cached listing is older than 30 days and GitHub cannot be reached
- **THEN** the old listing is used

### Requirement: Unused entries are removed
Entries not used for 90 days SHALL be removed, together with their files, when the cache is first used after a start.

#### Scenario: Picture unused for 90 days
- **WHEN** Home Assistant starts and a cached picture has not been used for 90 days
- **THEN** the picture and its file are removed

### Requirement: Options menu
The integration's options SHALL be a menu with three entries: Settings (TMDB API key and "Turn the image cache off"), "Delete channel logos" and "Delete programme pictures". Deleting SHALL empty that part of the cache and confirm it; logos and pictures are fetched again when next shown, and the programme on air is looked up again at the next poll.

#### Scenario: Delete channel logos
- **WHEN** the user chooses "Delete channel logos"
- **THEN** the logo cache is emptied, a confirmation is shown, and logos are fetched again when next shown

#### Scenario: Options menu in Home Assistant (manual)
- **WHEN** the user opens Settings → Devices & services → Loewe TV → Configure
- **THEN** the menu shows Settings, Delete channel logos and Delete programme pictures

### Requirement: Cache can be turned off
With "Turn the image cache off" set, the integration SHALL neither read nor write the disk cache and SHALL fetch logos and pictures online. Files already in the cache SHALL stay, for when the cache is turned on again.

#### Scenario: Cache turned off
- **WHEN** the cache is off and a logo is shown
- **THEN** the logo is fetched online and nothing is written to `/config/.cache/loewe`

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
