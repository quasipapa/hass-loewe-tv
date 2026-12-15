# programme-artwork Specification

## Purpose
Show a picture for the programme on air, for programmes in the Guide and for recordings, without requiring an account: TVmaze is always available, TMDB is used as well when the user enters an API key.

## Requirements

### Requirement: Sources and their order
The integration SHALL look a programme title up on TMDB first when a TMDB API key is set, and on TVmaze otherwise or when TMDB has no match. It SHALL try the full title first and then the series title, which is the part of the title before a dash with spaces around it (" - ", " – " or " — ").

#### Scenario: Episode title
- **WHEN** the programme is "Wilsberg - Unser tägliches Brot" and no source matches the full title
- **THEN** the integration looks up "Wilsberg" and shows its picture

#### Scenario: TMDB key set
- **WHEN** a TMDB API key is set and TMDB has a confident match
- **THEN** the TMDB picture is shown and TVmaze is not asked

#### Scenario: Rejected TMDB key
- **WHEN** TMDB answers that the API key is invalid
- **THEN** TMDB is no longer asked until the key is changed, and TVmaze is still used

### Requirement: Only confident TVmaze matches
A TVmaze result SHALL be used only when its show name equals the searched title after folding (case, umlauts written as "ae", "oe", "ue", accents, "&" as "and", punctuation and spaces ignored) and the show has a picture. Among several matches, a show whose premiere year equals a year given in the title, such as "(2018)", SHALL win, then TVmaze's own ranking.

#### Scenario: Umlauts
- **WHEN** the TV shows "Aktenzeichen XY... Ungelöst" and TVmaze names the show "Aktenzeichen XY... Ungeloest"
- **THEN** the TVmaze picture is used

#### Scenario: Similar but different show
- **WHEN** TVmaze returns only shows whose names differ from the title after folding
- **THEN** no picture is shown

### Requirement: TVmaze is asked politely
The integration SHALL send at most one TVmaze request every 0.5 seconds, well within TVmaze's limit of 20 requests in 10 seconds, also when the media browser asks for many Guide pictures at once.

#### Scenario: A full day of the Guide
- **WHEN** the user opens a Guide day with many programmes
- **THEN** the TVmaze requests are spaced at least 0.5 seconds apart

### Requirement: Where programme pictures appear
The media player picture SHALL be the current programme's picture, else the channel's logo. Programmes in the Guide SHALL show their picture, else the channel's logo. Recordings SHALL show the picture for their title, else the TV's own thumbnail. Pictures in the media browser SHALL also load when Home Assistant is opened through a reverse proxy that merges consecutive slashes in a path.

#### Scenario: Programme without a picture
- **WHEN** no source has a picture for the programme on air
- **THEN** the media player shows the channel's logo

#### Scenario: Programme picture on the TV (manual)
- **WHEN** the TV shows a series that TVmaze knows
- **THEN** the media player in Home Assistant shows the series picture

#### Scenario: Recordings behind a reverse proxy that merges slashes
- **WHEN** the user opens Recordings in the media browser through a reverse proxy that merges consecutive slashes, and one recording has a picture for its title and another only the TV's own thumbnail
- **THEN** both recordings show their picture, as they do through the local address

### Requirement: Network errors are not misses
When a source cannot be reached, the integration SHALL show no picture for now and SHALL ask again the next time the title comes up, instead of remembering that the title has no picture.

#### Scenario: TVmaze unreachable
- **WHEN** TVmaze cannot be reached while a title is looked up
- **THEN** the title is looked up again when it is next shown
