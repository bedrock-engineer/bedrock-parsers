# BRO data quirks

What is odd about BRO's API and about the data in real BRO files, and can give wrong results if you
don't know it. This is about the BRO itself, so it is true whatever parser you use.

The numbers come from two sources:

- **The sample:** 97 CPTs from BRO's public API, taken in December 2026. They were picked to cover
  different cases, such as both quality regimes and the deepest CPTs. So a number shows that
  something happens, not how often it happens in the whole BRO.
- **The full sets** that PDOK publishes, with every CPT, BHR-GT, BHR-G and GMW.

## What BRO's API gives

### A file holds more than the BRO entry

Every file from the API has the same parts, whatever the BRO registration type:

```
dispatchDataResponse
├── responseType
├── requestReference      the name you gave the request, or "-"
├── dispatchTime          the time of the download
└── dispatchDocument
    └── CPT_O             the BRO entry
```

Everything outside `dispatchDocument` is about the request, not about the entry. So two downloads of the
same entry are different files.

### The public API leaves things out

The party that delivered the data (`deliveryResponsibleParty`) and the owner's own ID for the entry
(`objectIdAccountableParty`) are empty in every test document, of all eight BRO registration types. The company that did
a CPT (`researchOperator`) is empty in all 97 CPTs of the sample. An empty value here does not mean that the file
is wrong. The owner (*bronhouder*) itself is there, as `deliveryAccountableParty`.

The BRO only gives these values to the owner and to the party that delivered the data, through another service
that needs an authorization. They get the entry in another element, with the same object properties: `CPT_O_DP` instead of
`CPT_O`. Every BRO registration type has such elements that end in `_DP`. The public API never returns one, so there is
no test document with one.

### An entry that was taken out of registration has no data

The API still responds to a request for such an entry, but only with its BRO-ID and when it was deregistered, in a
`BRO_DO` element. The parser raises `NotTheRegistrationObject`.

### A rejected request still gives a file

When the API rejects a request, it responds with HTTP status 400 and an XML file with no BRO entry in it. The file
says why, in Dutch, in `rejectionReason`:

| Request | `rejectionReason` |
|---|---|
| `…/objects/<BRO-ID>` for a BRO-ID that does not exist | `Registratieobject CPT999999999999 bestaat niet.` |
| `…/characteristics/searches` for an area with more than 2000 entries | `Het aantal objecten is groter dan 2000. Pas de kenmerken van uw verzoek tot levering aan.` |
| A request that is wrong itself, such as a BRO-ID of another BRO registration type or a radius over 10 km | `Er zijn één of meer fouten geconstateerd in de kenmerken verzameling.` |

The last reason says only that something is wrong. What is wrong is in a `criterionError` for each mistake, in
order, in its `specification`: `{BroDispatchDataRequest.broId} = BHR000000351618 heeft geen correct formaat: moet
zijn CPTNNNNNNNNNNNN.`

So a file that you saved without looking at the status can be a rejection. The parser raises `RejectedRequest`,
with BRO's `reason` and, in `errors`, the `specification` of each `criterionError`.

Look for `responseType` by its name, not by its namespace. In December 2026 all eight rejections we saw had the
namespace `http://www.broservices.nl/xsd/brocommon/3`, while all 11,757 files with data of CPTs and BHR-GTs in
Zeeland had `…/brocommon/3.0`. A program that looks for `responseType` in `…/3.0` doesn't find it in a
rejection.

### Status 200 does not mean that there is data

A characteristics search with a body that is not JSON gets status 200, with JSON inside a `<string>` element:
`"valid" : false`. A search without an area gets status 417 and JSON, not XML. The parser reads neither as a BRO
entry. It says that `dispatchDocument` is missing, or that the file is not XML.

### A search gives a summary, which leaves out values that its XSD requires

A search, such as `…/characteristics/searches`, responds with the characteristics of each entry it finds: a summary,
such as its BRO-ID, its locations and when it was registered, in an element of its own, such as `CPT_C`. The parser
reads them with `characteristics`, with the object schema of that element.

- **Only a CPT, BHR-GT, BHR-G and GMW have them.** The XSDs of a FRD, GAR, GLD and GMN have no such element.
- **A value that the entry has as nil is left out**, although the XSD requires it. In the CPTs in one small area near
  Vlissingen, in December 2026, 61 of 68 had no `predrilledDepth`, which their files have as `xsi:nil`. The parser keeps
  such an entry, with the value as `null` and a warning, so that a search finds every entry.
- **There is no `latestAdditionTime`**, only `objectRegistrationTime` and `latestCorrectionTime`. To see whether an
  entry changed since you downloaded it, compare those two: a search does not show an addition.
- **`srsDimension`** gives the number of coordinates of a location. The parser checks it against `gml:pos`.
- **The XSD allows a `BRO_DO` among the entries**, for an entry that was taken out of registration. It has only a
  BRO-ID, no characteristics. The parser leaves it out, and one Python warning names the BRO-IDs. None of our searches
  had one, in December 2026.

### A GMW or GMN comes as it is now, or as it was first delivered

A monitoring well changes after it is built: a tube is shortened, or its top is measured again. BRO's API
can give the same well in two ways, with the same object properties but not the same values:

| Request | `registrationObject` | Values |
|---|---|---|
| `…/objects/<BRO-ID>` | `GMW_PO` | As they are now. `intermediateEvent` says what happened and when, but `eventData` is empty |
| `…/objects/<BRO-ID>?fullHistory=ja` | `GMW_PPO` | As first delivered. `eventData` in `intermediateEvent` holds what changed since |

For `GMW000000012500`, the top of the tube (`tubeTopPosition`) is at 23.42 m in the `GMW_PO` and at 23.48 m
in the `GMW_PPO`, because it was measured again in 2016. So look at `registrationObject` before you use a
height, and don't mix the two. Both files are in `bro-xml/testdata/gmw/`.

`?fullHistory=nee` also gives the `GMW_PPO`. According to
[BRO's API specification](https://publiek.broservices.nl/gm/gmw/v1/openapi), it only matters whether the
parameter is there, not what its value is. So leave it out to get the current values.

A GMN comes in the same two ways, as `GMN_PO` and `GMN_PPO`.

## Every BRO registration type

### An unknown date is not an empty date

A date can be `onbekend`. The parser then returns `{"voidReason": "onbekend"}` instead of a text. In
the sample this is the case for the final processing date of 45 CPTs, and for the date the location
was measured of 26.

A date can also be only a year, such as the construction date `1957` of a monitoring well.

### Some yes/no values are text

An object property that can only be `ja` or `nee` becomes a boolean. One that can also be `onbekend` stays
text, so `"nee"` counts as true in an `if`. Examples are `additionalInvestigationPerformed` (CPT),
`rooted` (BHR-G) and `tubeInUse` (GMW).

`onbekend` is common in data under IMBRO/A, the quality regime for older data. In the sample, the
three object properties about processing, such as `signalProcessingPerformed`, are `onbekend` for all 47 CPTs
under IMBRO/A, and for none of the 50 under IMBRO.

### Not every location is in RD, and not every height is in NAP

| In the full sets | CRS of the delivered location | Height relative to |
|---|---|---|
| 314 CPTs, 314 BHR-GTs and 177 BHR-Gs | WGS84 (EPSG:4326) | LAT or MSL |
| 262 GMWs and 2 CPTs | ETRS89 (EPSG:4258) | NAP |
| All others | RD (EPSG:28992) | NAP |

The standardized location is always in ETRS89.

The height of the ground level can be missing too: for 3,950 GMWs, 384 BHR-Gs and 182 CPTs.

## CPT

### The measurements are not in order of penetration

In 76 of the 97 CPTs, the rows of `cptResult` come in blocks. Within a block the penetration length
goes up, but the next block can start higher up again. This happens up to 28 times in one CPT. Sort by
`penetrationLength` before you plot or calculate anything. In the sample it has no duplicates.

### Depth is not always there

`depth` is empty in every row of 14 of the 97 CPTs, and in some rows of 2 others. Only
`penetrationLength` is always there. It is measured along the rod, so it is larger than the depth when
the rod is not vertical.

### The times say less than they seem to

- `resultTime` is the same as `phenomenonTime` in all 97 CPTs, so it does not say when the results were
  ready.
- `timePosition` is only a date in the 47 CPTs under IMBRO/A, and a date with a time in the 50 under
  IMBRO.

## GMW

### The XSD says a well can have no location

In the XSD of the GMW messages, `deliveredLocation`, `deliveredVerticalPosition` and `standardizedLocation` are
optional: `dsgmw:GMW_PO_DPType`, which every GMW message extends, makes them `minOccurs="0"` without saying why.
BRO's catalogue requires all three, and so do BRO's own model of a well in `gmwcommon.xsd` and the XSDs of CPT,
BHR-GT and BHR-G. Every GMW we have has all three. So `gmw-source.json` makes them
[required](bro-keywords.md#required-values), and a GMW without one is refused.
