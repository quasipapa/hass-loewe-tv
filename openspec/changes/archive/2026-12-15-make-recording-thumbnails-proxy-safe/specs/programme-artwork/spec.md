# Spec Delta

## MODIFIED Requirements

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
