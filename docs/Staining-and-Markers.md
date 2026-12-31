# Staining, antibodies, probes and biomarker results in SDPI

This is a design note for the SDPI pathology extension of SPHN. It describes how the **staining** of a pathology sample is modeled, how the **antibodies, marker panels and probes** used in a staining are described, where the **results** of a staining (biomarker readouts and scores) go, and how a separate **pathology marker database** fits in.

It was written on 2026-12-17 and last updated on 2026-12-31. It is based on:

* the SDPI rows (release 2027.2) in the workbook `SPHN-v2027-1-prerelease-template-and-SDPI-dataset_2026-12-18_v06.xlsx`, Concepts sheet, the block after Tissue Section;
* the SPHN 2027.1 pre-release dataset in the same workbook;
* the SPO dataset 2026.1 (Swiss Personalized Oncology), [SPO-2026-1-dataset.xlsx](https://git.dcc.sib.swiss/project-space/spo/rdf-schema/-/blob/main/version-2-release-2026-1/dataset/SPO-2026-1-dataset.xlsx?ref_type=heads), schema documentation at [biomedit.ch/rdf/sphn-schema/spo](https://www.biomedit.ch/rdf/sphn-schema/spo);
* the marker list and the "recommended structure" in VK's email on a pathology marker database;
* SNOMED CT CH release 2025-12-07 (`snomed-ct-CH-20251207.ttl`), in which every SNOMED CT code in this note was checked.

**In DICOM2SPHN the Staining (2026-12-22) and the Antibody (2026-12-23) are implemented**, with a code from the stain substances or the staining technique, and an Antibody with a Protein target from a fixed marker table (see [DICOM](#dicom) and [step 10 of the implementation brief](SDPI-Implementation-Brief.md#10-antibody-probe-and-marker-panel-done-2026-12-23)). The probe, the marker panel and the test results are not implemented. For the whole-slide image itself, see [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md). For the SampleProcessing chain, see [Sample-Processing.md](Sample-Processing.md).


## Contents

1. [The question](#the-question)
2. [Overview of the model](#overview-of-the-model)
3. [Staining](#staining)
4. [Antibody (from SPO) and the clone](#antibody-from-spo-and-the-clone)
5. [Marker Panel (from SPO)](#marker-panel-from-spo)
6. [Probe](#probe)
7. [Fluorophore and chromogen](#fluorophore-and-chromogen)
8. [Results and scoring: not on the staining step](#results-and-scoring-not-on-the-staining-step)
9. [Molecular pathology linkage](#molecular-pathology-linkage)
10. [What SDPI took from SPO, and how](#what-sdpi-took-from-spo-and-how)
11. [SPHN should add these SPO concepts to its core](#sphn-should-add-these-spo-concepts-to-its-core)
12. [Pathology Image Digitization (SPO) vs Whole Slide Imaging Series (SDPI)](#pathology-image-digitization-spo-vs-whole-slide-imaging-series-sdpi)
13. [The pathology marker database](#the-pathology-marker-database)
14. [Comparison with HL7 FHIR](#comparison-with-hl7-fhir)
15. [DICOM](#dicom)
16. [Open points](#open-points)
17. [See also](#see-also)


## The question

How should staining be modeled? The first idea was:

* an SDPI *Staining Process* class as a subclass of SPHN *Sample Processing*;
* `hasInput` and `hasOutput` pointing to an SPHN Sample or a subclass such as SDPI Tissue Section;
* a property for "special stains" such as H&E, with the value set "descendants of SNOMED CT 127790008 |Staining method (procedure)|";
* something for immunohistochemistry (IHC), immunofluorescence (IF), chromogenic and fluorescence in situ hybridization (CISH, FISH): marker names and probe names.

The problem: there are hundreds of markers and probes. How to structure them?

The answer in short:

1. **Staining is a Sample Processing step.** `sdpi:Staining` is a subclass of SPHN Sample Processing.
2. **Markers and probes are not listed in the schema.** The staining links to an *Antibody* or a *Probe*, and that has a **target**: an SPHN Protein (UniProtKB), Gene (HGNC) or Variant Descriptor. These are existing code systems with all markers in them. The schema never needs a new release for a new marker.
3. **Antibody, Marker Panel and the molecular test concepts come from SPO**, which already models them. SDPI copies them as `sdpi:` concepts (see [What SDPI took from SPO](#what-sdpi-took-from-spo-and-how)). Probe is new and is built the same way as Antibody.
4. **Results are not on the staining.** A biomarker readout (ER 90 %, HER2 2+, MLH1 lost) is a test result, recorded with a Molecular Test and its Molecular Test Result (also copied from SPO). Named scores (Allred, H-score, CPS) are assessments.
5. **Knowledge about markers** (diagnostic category, organ system, clinical relevance, evidence level) does not belong in patient data. It goes in a separate **pathology marker database**, keyed on the same target codes.


## Overview of the model

```
 Tissue Block ──[sectioning]──► Tissue Section ◄── hasSample ── Histology Slide ◄── hasSlide ── Whole Slide Imaging Series
                                     ▲
                                     │ hasInput
                                     │
                              ┌──────┴───────┐        hasPredecessor (previous staining round)
                              │   Staining   │──────────────────────────────► Staining
                              │ (Sample      │
                              │  Processing) │── hasCode ─► 104210008 |Hematoxylin and eosin stain method| ...
                              └──┬────┬────┬─┘── hasMedicalDevice ─► Medical Device (slide stainer)
                 hasAntibody     │    │    │  hasProbe
                   ┌─────────────┘    │    └──────────────┐
                   ▼                  ▼ hasMarkerPanel    ▼
               Antibody ◄─hasAntibody─ Marker Panel      Probe
                 │  clone, clonality, vendor, ...          │  type, vendor, ...
                 │ hasTarget                               │ hasTarget
                 ▼                                         ▼
     Protein (UniProtKB) / Gene (HGNC) /         Gene (HGNC) / Variant Descriptor
     Variant Descriptor


 Results (not on the staining):

 Lab Test Event ── hasSample ─► Tissue Section
        │
        └─ lab test ─► Molecular Test ── target ─► Protein / Gene / Variant Descriptor
                             │
                             └─ result ─► Molecular Test Result: quantity (e.g. 90 %), code (Positive, Weak, Absent, ...),
                                                │            compartment (Tumor, Stroma, Immune Infiltrate), cell type (e.g. Macrophage),
                                                │            subcellular location (e.g. Nucleus, Cell membrane)
                                                │
                                                └─ finding ─► Variant Finding: Variant Descriptor, allele frequency

 Assessment (e.g. Allred score, HER2 score, PD-L1 CPS) ── result ─► Assessment Result


 Outside the schema (no property points to it, joined on shared codes):

 ┌ Pathology marker database (reference resource, like a terminology) ───────────────────────┐
 ┆  target codes (HGNC, UniProtKB, Variant Descriptor)                                       ┆
 ┆    of Antibody, Probe and Molecular Test ─────────────────────────► marker table          ┆
 ┆  Antibody clone, product code, RRID ──────────────────────────────► reagent table         ┆
 ┆  Marker Panel identifier ─────────────────────────────────────────► panel definitions     ┆
 ┆  label of a staining (chromogen, counterstain, fluorophore,                               ┆
 ┆    hapten): not yet a schema property (open point 6) ─────────────► label value set       ┆
 ┆                                                                                           ┆
 ┆  holds per marker: group (VK's A–H), diagnostic category, scoring system,                 ┆
 ┆  clinical relevance, evidence level                                                       ┆
 └┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┘
```

See [The pathology marker database](#the-pathology-marker-database) for its tables and how to build it.

A typical immunohistochemistry case in this model:

1. A **Tissue Section** is cut from a **Tissue Block** and placed on a **Histology Slide**.
2. A **Staining** has the section as input, the code 13269000 |Immunocytochemical stain (procedure)|, an **Antibody** (target ER protein, clone SP1, vendor, catalog number) and the slide stainer as medical device.
3. The slide is scanned: a **Whole Slide Imaging Series** with `hasSlide` → the Histology Slide.
4. The pathologist reads the slide: a **Lab Test Event** on the section with a **Molecular Test** (LOINC code for ER by immune stain, target ER), and a **Molecular Test Result** with quantity 90 % and code Strong.


## Staining

`sdpi:Staining` is a subclass of SPHN Sample Processing. Its meaning binding is SNOMED CT 127790008 |Staining method (procedure)|. Its cardinalities to Administrative Case, Subject Pseudo Identifier and Source System are 0:n, 0:n and 1:n, as for the SPHN Library Preparation, which is also a Sample Processing.

| Property | Type | Card. | Notes |
|---|---|---|---|
| code (inherited) | Code | 0:1 | descendant of 127790008 \|Staining method (procedure)\|; descendant of 426329006 \|Fluorescence in situ hybridization (procedure)\| |
| input (inherited) | Sample | 0:n | the stained sample, e.g. a Tissue Section |
| output (inherited) | Sample, without Tumor Specimen | 0:n | usually empty: a staining does not make a new sample |
| start datetime (inherited) | temporal | 0:1 | sensitive |
| quality control metric (inherited) | Quality Control Metric | 0:n | |
| predecessor (inherited) | Sample Processing | 0:n | the previous staining round in sequential or multiplex staining, or the sectioning step |
| standard operating procedure (inherited) | Standard Operating Procedure | 0:1 | the staining protocol |
| sdpi:antibody | sdpi:Antibody | 0:n | IHC and IF |
| sdpi:marker panel | sdpi:Marker Panel | 0:1 | multiplex staining with a defined panel |
| sdpi:probe | sdpi:Probe | 0:n | FISH and CISH |
| medical device (staining instrument) | Medical Device, without Access Device, Implant, Imaging Device and Lab Analyzer | 0:1 | e.g. an automated slide stainer (Ventana, Leica, Dako) |

### How to use it

* **One Staining per staining step.** H&E on a section is one Staining with the H&E code and no antibody.
* **IHC and IF:** one Staining with one Antibody. Several antibodies on one section at the same time (multiplex) are one Staining with several antibodies, or with a Marker Panel.
* **Sequential staining** (stain, image, strip, stain again): one Staining per round, linked with `predecessor`.
* **ISH:** one Staining with one or more Probes.
* **Output** stays empty unless the lab records the stained section as a new sample with its own identifier. The stained sample is the same physical section as the input.
* **The slide** is reached through the sample: Histology Slide `hasSample` → Tissue Section ← Staining `hasInput`. The Staining does not point to the slide, because SPHN Sample Processing works on samples, and a slide can hold several sections.

### Why a Sample Processing

* It is the SPHN concept for "a process that prepares a sample for a subsequent process". Staining prepares a section for microscopy and imaging.
* It already has input, output, predecessor, SOP, start datetime and quality control metric.
* SPHN has the same pattern for sequencing: Library Preparation is a Sample Processing, and Sequencing Assay has a `predecessor`. In SPO, the Imaging Mass Cytometry Assay also has a Sample Processing as `predecessor`.

### Why a Medical Device for the stainer

The automated slide stainer is linked with the SPHN property `hasMedicalDevice` to a **Medical Device**, contextualized as *staining instrument*.

* **Not a Lab Analyzer.** SPHN uses `hasInstrument` → Lab Analyzer on Lab Test for the analyzer that *assesses* a sample: description "laboratory analyzer used to assess medical laboratory samples", meaning binding 30234008 |Medical laboratory analyzer|. A slide stainer *prepares* a sample and is a different kind of machine. In SNOMED CT, 702231001 |Microscope slide stainer| is not under 30234008 but under 705215000 |Laboratory instruments and equipment|. Lab Analyzer is therefore excluded from the range.
* **No new class or property.** A separate SDPI *Lab Instrument* class with its own property was considered. It would have the same properties as Medical Device (type code, product code, software). Medical Device is an SPHN core concept, and its description explicitly includes "instruments … in vitro diagnostics".
* **The same pattern as SPHN.** SPHN links devices with `hasMedicalDevice` on Measurement, Sample and Oxygen Administration Event, and narrows them with excluded types on the property row.
* **The type of the stainer** goes into the type code of the Medical Device. Its value set (descendant of 272181003 |Clinical equipment and/or device|) contains 702231001 |Microscope slide stainer (physical object)|. The vendor product goes into the product code.

### The code value set

The SNOMED CT codes from the first proposal were checked in the CH release 2025-12-07. All of them exist, but **IHC, IF and ISH are not under 127790008 |Staining method|**, so "descendant of 127790008" alone would leave them out:

| First proposal | Where it is in SNOMED CT | Used instead |
|---|---|---|
| 104210008 \|Hematoxylin and eosin stain method (procedure)\| | under 127790008 Staining method | kept |
| 117617002 \|Immunohistochemistry procedure (procedure)\| | under 108257001 Anatomic pathology procedure | 13269000 \|Immunocytochemical stain (procedure)\|, which is under 127790008 |
| 30662005 \|Fluorescent immunoassay (procedure)\| | under Chemical method and Immunology laboratory test: a serology test | 406867009 \|Immunofluorescent stain method (procedure)\|, which is under 127790008 |
| 426329006 \|Fluorescence in situ hybridization (procedure)\| | under Cytogenetic procedure and Nucleic acid hybridization procedure | kept, added to the value set explicitly |
| CISH | only the technique 787997001 \|Chromogenic in situ hybridization technique (qualifier value)\|, no procedure | to be requested from SNOMED International (noted in the row) |

Other useful codes under 127790008: 37926009 |Microbial stain method| (used by SPHN Microbiology Microscopy Lab Test), and for direct immunofluorescence of tissue 127796002 |Direct tissue immunofluorescence procedure| (not under 127790008; add it to the value set if needed).

**Procedure codes, not technique codes.** SNOMED CT has both a procedure hierarchy (127790008 Staining method, …) and qualifier values for techniques (703857004 |Staining technique|, 1367716005 |Hematoxylin and eosin stain technique|, 708097004 |Immunohistochemistry technique|, 1303773004 |Fluorescence in situ hybridization technique|). The *code* of a Sample Processing describes the process, so the procedure codes are used. SPHN does the same in the Microbiology Microscopy Lab Test: its *staining method code* is "descendant of 37926009 |Microbial stain method (procedure)|".

**Cardinality.** The code is 0:1, as in Sample Processing, because a DICOM file or a lab system does not always give it. Make it 1:1 if every staining must be coded.


## Antibody (from SPO) and the clone

`sdpi:Antibody` is a copy of `spo:Antibody` from SPO 2026.1, plus a clone property.

| Property | Type | Card. | Value set / notes | From |
|---|---|---|---|---|
| type code | Code | 0:1 | SNOMED CT: descendant of 68498002 \|Antibody (substance)\|; NCIT: descendant of C16295 \|Antibody\| | spo:Antibody |
| product code | Code | 0:1 | commercial product | spo:Antibody |
| sdpi:vendor name | string | 0:1 | | spo:hasVendorName |
| identifier | string | 0:1 | the vendor catalog number | spo:Antibody |
| organism | Organism | 0:1 | the host species (e.g. rabbit, mouse) | spo:Antibody |
| sdpi:target | Gene; Variant Descriptor; Protein | 1:1 | what the antibody binds | spo:hasTarget |
| sdpi:reactive organism | Organism | 0:n | the species whose target the antibody recognizes (reactivity) | spo:hasReactiveOrganism |
| sdpi:clonality code | Code | 0:1 | 49616005 \|Monoclonal antibody (substance)\|; 35310003 \|Polyclonal antibody (substance)\| | spo:hasClonalityCode |
| **sdpi:clone** | string | 0:1 | name of the clone, e.g. 22C3 or SP263 | **new in SDPI** |

### The target

The target is the answer to "there are hundreds of markers". A marker is not a value in an SDPI value set. It is the target of the antibody, coded with:

* **Protein** (UniProtKB) for most IHC markers: ER, PR, HER2, Ki-67, CD3, MLH1, …;
* **Gene** (HGNC) when a protein code is not practical;
* **Variant Descriptor** for **mutation-specific antibodies**: BRAF V600E, IDH1 R132H, H3 K27M. A protein code cannot say "only the mutated form".

CD markers map to their protein, e.g. CD3 to the CD3 epsilon chain. Some markers are not a single protein or variant: histone modifications such as H3K27me3, or EBER (an EBV RNA, which is a probe target, not an antibody target). For these the clone and the vendor product identify the reagent.

### Why the clone was added

SPO has no clone property. Clones were added in SDPI because **antibodies against the same target are not interchangeable**:

* PD-L1: 22C3, SP263, SP142 and 28-8 are different assays with different cut-offs and different approved therapies (companion diagnostics). A PD-L1 TPS of 50 % only means something together with the clone.
* MMR proteins, ER, HER2: labs validate specific clones, and the clone is part of quality assurance.
* Research data sets compare clones.

The clone is a string (e.g. "SP1", "22C3", "ES05", "KP1") with cardinality 0:1, because polyclonal antibodies have no clone. A more stable identifier for a specific antibody product is a Research Resource Identifier (RRID) from the Antibody Registry; it can go in the identifier or product code, or in the [marker database](#the-pathology-marker-database). DICOM2SPHN writes it as the *product code* (an SPHN Code with the coding system `RRID`), and the catalog number as the *identifier* (decision of 2026-12-23).


## Marker Panel (from SPO)

`sdpi:Marker Panel` is a copy of `spo:Marker Panel`: "an identifiable set of markers".

| Property | Type | Card. | Value set / notes | From |
|---|---|---|---|---|
| identifier | string | 0:1 | | spo:MarkerPanel |
| sdpi:lot number | string | 0:1 | | spo:hasLotNumber |
| sdpi:antibody | sdpi:Antibody | 0:n | the antibodies of the panel | spo:hasAntibody |
| code | Code | 0:n | markers that are not antibodies, e.g. DAPI. NCIT: descendant of C45678 \|Industrial Aid\|; SNOMED CT: descendant of 105590001 \|Substance (substance)\| | spo:MarkerPanel |

Use a Marker Panel for multiplex immunofluorescence and imaging mass cytometry panels, and for commercial kits that are used as one unit. For a single IHC antibody, link the Antibody directly from the Staining.


## Probe

`sdpi:Probe` is new in SDPI. It is the in situ hybridization counterpart of the Antibody and is built the same way, so that both can be used and queried alike. The only difference is the type: a qualitative value set instead of a type code (see [The probe type](#the-probe-type)).

Meaning binding: 257435004 |Gene probe (physical object)|. This is the only SNOMED CT concept for this kind of probe in the CH release; the other "probe" concepts are surgical and measuring devices.

| Property | Type | Card. | Value set / notes |
|---|---|---|---|
| type | qualitative | 0:1 | Break Apart; Single Fusion; Dual Fusion; Extra Signal; Enumeration; Locus Specific; Whole Chromosome Paint; Telomeric |
| product code | Code | 0:1 | commercial product |
| sdpi:vendor name | string | 0:1 | same property as on Antibody |
| identifier | string | 0:1 | vendor catalog number |
| sdpi:target | Gene; Variant Descriptor | 1:n | same property as on Antibody |

The target is 1:n because a dual fusion probe targets two genes (e.g. BCR and ABL1). Viral targets such as EBER (EBV-encoded RNA) are a Gene with the organism Epstein-Barr virus; the SPHN Gene already has an `organism`.

### The probe type

The type says how the probe is designed, and therefore what its signals mean:

| Value | Meaning | Examples |
|---|---|---|
| Break Apart | two differently labeled probes on both sides of a breakpoint in one gene; split signals show a rearrangement with any partner | ALK, ROS1, MYC, BCL2 |
| Single Fusion | one probe per partner gene; a fused signal shows a specific translocation | |
| Dual Fusion | probes spanning the breakpoints of both partner genes; two fused signals show a reciprocal translocation | BCR::ABL1, PML::RARA, IGH::CCND1 |
| Extra Signal | like dual fusion, but one probe is larger, so an extra small signal marks the translocation | BCR::ABL1 ES |
| Enumeration | centromeric (CEP) probe for counting the copies of a chromosome, often as reference for a locus specific probe | CEP17 with HER2 |
| Locus Specific | probe for one gene or region, for counting its copies (amplification, deletion) | ERBB2 (HER2), MDM2, CDKN2A |
| Whole Chromosome Paint | pool of probes along a whole chromosome | |
| Telomeric | probe for a telomeric or subtelomeric region | |

**Why a qualitative value set and not a type code.** No terminology has generic concepts for probe types:

* SNOMED CT (CH 2025-12-07): 257435004 |Gene probe| has no descendants. There is only the technique 702674005 |Nucleic acid hybridization probe technique (qualifier value)|.
* NCIT (26.11e): only gene-specific products under C451 |DNA Probes|, such as C120389 *RARA Dual Color Break-Apart Rearrangement Probe*, C120388 *PML/RARa Dual Fusion Probe* and C121976 *CEP 7 Probe*. They mix the design with the target, which SDPI already records in `target`, and the list will never be complete. Chromosome painting (C18154) exists only as a procedure.

So the type uses the SPHN property `hasType` with a qualitative value set, as SDPI already does for the Optical Filter type. If SNOMED CT or NCIT add generic probe types later, the type can be replaced by a `type code`.

**How to use it:**

* **One Probe is one probe set as sold.** A dual fusion kit is one Probe with the type *Dual Fusion*, two targets and one product code.
* **A locus specific probe with a centromeric control** (e.g. HER2 with CEP17) is two Probes, *Locus Specific* (target ERBB2) and *Enumeration* (chromosome 17), when they are recorded separately. When the lab records the kit as one product, it is one Probe with the type of its main design, here *Locus Specific*, and both targets.
* **The number of colors** (dual color, tri-color) is not part of the type. It is a property of the labels, see [Fluorophore and chromogen](#fluorophore-and-chromogen).


## Fluorophore and chromogen

**Not modeled yet.** This is a possible next step.

A staining makes its target visible with a **label**:

* in brightfield IHC and CISH, a **chromogen** that gives a colored precipitate, e.g. DAB (brown) or Fast Red;
* in IF and FISH, a **fluorophore**, e.g. FITC, Cy3, Alexa Fluor 488, or a fluorophore attached to a probe;
* in imaging mass cytometry, a metal isotope (SPO handles this inside its own assay).

Why it matters:

* **Multiplex immunofluorescence:** each marker has its own fluorophore and is imaged in its own channel. In DICOM a channel is an **Optical Path** (with illumination, filter and wavelength, see [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md)). To know which channel of the image shows which marker, the data needs the chain *Optical Path → fluorophore → antibody → target*.
* **Multiplex chromogenic IHC:** two or three chromogens on one slide; the color tells which marker is which.

Options:

| Option | Where | Pro | Con |
|---|---|---|---|
| A. `label code` on Antibody and Probe | the reagent | simple; directly conjugated antibodies and labeled probes carry their label | wrong for indirect detection, where the label is on a secondary antibody or detection kit and the same primary antibody can be used with different labels |
| B. a small "staining reagent use" concept on the Staining: antibody or probe + label code + channel | the staining step | correct for indirect detection and multiplex | one more concept |
| C. link from SDPI Optical Path to the target, antibody or label | the image | answers "what is in this channel" directly | the image then depends on the staining model |

A combination of B and C fits best: the staining says which label belongs to which antibody, and the Optical Path refers to the label (or the antibody) it shows. The value set for the label code still has to be chosen. As shown below, neither DICOM nor SNOMED CT has a usable list.

### What DICOM has

Checked in the current DICOM edition (PS3.3, PS3.16):

* **The stain is one row.** TID 8003 "Specimen Staining" has a single row: *Using substance* (424361007 SCT). Its value is a code from CID 8112 "Specimen Stain" or free text. It has no separate rows for chromogen, fluorophore, antibody or detection system. TID 8001 "Specimen Preparation" includes TID 8003 when the processing type is 127790008 Staining.
* **CID 8112 "Specimen Stain"** (extensible, about 250 SNOMED CT substances) is almost all classic histology stains. It has:
  * generic fluorescence entries: 35352008 fluorescent stain, 255800009 immunofluorescent stain, 85596006 fluorescein stain, plus rhodamine, acridine orange, auramine and thioflavine stains;
  * chromogen-like enzyme-substrate stains: 40718007 Fast red B salt, 76633005 Fast red TR salt, 47486002 Fast red ITR, the Fast blue salts, 406974003 peroxidase stain and 406971006 alkaline phosphatase stain.
* **Missing from CID 8112:** DAB, AEC, DAPI, Hoechst, FITC, Alexa Fluor and Cy3/Cy5.
* **CID 4412 "Specimen Stain for Confocal Microscopy"** (10 codes) is only for skin confocal microscopy (TID 8301). It is not useful here.
* **The channel is described, but not its content.** The Optical Path module (C.8.12.5) has:
  * the illumination wavelength (0022,0055);
  * the excitation filters (0022,0017) and emission filters (0022,0018), each with a pass-through wavelength and pass band;
  * a Channel Description Code Sequence (0022,001A), which gives the light color sensed by each channel.

  TID 8010 "Slide Imaging Parameters" adds the illumination wavelength, the spectral band (CID 8122) and the filter type (CID 8124).
* **The missing link:** no attribute or template row ties an Optical Path to the fluorophore, antibody or target it shows. A DICOM image can say "excitation 488 nm", but not "CD8 with Alexa Fluor 488". The chain *Optical Path → fluorophore → antibody → target* therefore has to be modeled in SDPI (option C). It cannot be taken from DICOM.

### What SNOMED CT has

Checked in SNOMED CT CH 2025-12-07:

* **Missing:** diaminobenzidine (DAB), aminoethylcarbazole (AEC), DAPI, FITC, and the Alexa and Cy dyes.
* **Present:**
  * the Fast red salts (above) and 78869007 Nuclear fast red stain;
  * 34101007 Phycoerythrin;
  * 421940009 Bisbenzimide (the Hoechst compound). It is classified under the anthelmintic substances, not under the tissue stains.
* **Techniques only, as qualifier values:** 708069005 Chromogenic technique, 787997001 Chromogenic in situ hybridization technique and 1303773004 Fluorescence in situ hybridization technique.

### What NCIT and ChEBI have

Checked on 2026-12-20, NCIT 26.12b through the NCI EVS API and ChEBI through the EBI OLS:

| Label | SNOMED CT | NCIT | ChEBI |
|---|---|---|---|
| DAB (3,3'-diaminobenzidine) | – | – | CHEBI:90994 |
| AEC (3-amino-9-ethylcarbazole) | – | – | – |
| Fast Red TR | 76633005 | – | – |
| Hematoxylin | 12710003 | C75425 | CHEBI:51686 |
| Nuclear fast red | 78869007 | – | CHEBI:88178 |
| BCIP (with NBT, for alkaline phosphatase) | – | – | CHEBI:75508 |
| DAPI | – | C122989 | CHEBI:51231 |
| Hoechst 33342 | – | – | CHEBI:51232 |
| FITC | – | – (only conjugates) | CHEBI:37926 |
| Cy3, Cy5 | – | – | CHEBI:37987, CHEBI:37989 |
| Alexa Fluor 488 | – | only the family, C96647 \|Alexa Fluor\| | CHEBI:52661 |
| Texas Red | – | – | CHEBI:51247 |
| Phycoerythrin | 34101007 | – | – (a protein) |
| class "fluorophore" | – | C503 \|Fluorochrome Dye\| (children: DAPI, rhodamine and three nucleic acid dyes) | CHEBI:51217 *fluorochrome*, a role |
| class "chromogen" | – | – | CHEBI:75050 *chromogenic compound*, a role |

* **NCIT** is already imported by SDPI, but it has only a few labels. Its "DAB" (C28954) is a retired concept for 4-dimethylaminoazobenzene, not diaminobenzidine: do not use it.
* **ChEBI** has almost all of them. However:
  * it is not one of the SPHN coding systems, so SDPI would have to add it to the Coding System and Version sheet and import it;
  * fluorochrome and chromogenic compound are *roles* in ChEBI, not parent classes, so a "descendant of" value set does not work. The value set has to list the codes.
  * AEC, TRITC and the vendor chromogens (Permanent Red, Opal and the like) are missing there too.

So a label code needs:
* SNOMED CT where a code exists (CID 8112);
* plus ChEBI as an extra coding system with a listed value set, or a request to SNOMED International for DAB, AEC, DAPI, FITC, and the Alexa and Cy dyes.

A first label value set, with these codes for 50 labels, is in the marker database (sheet *Labels*, see [Version 0.3](#version-03-draft-2026-12-31)).


## Results and scoring: not on the staining step

The marker-database proposal lists, per marker: *scoring*, *interpretation*, *compartment* and *clinical relevance*, and asks for biomarkers such as MSI and MMR status, HER2, ER, PR, PD-L1, KRAS, NRAS and BRAF. These are **results** of reading a stained slide, or of a molecular test. They are not properties of the staining process:

* a staining is done once, but a slide can be read several times (by two pathologists, or by an algorithm);
* one staining can give several results (ER %, intensity, Allred score);
* the same result can come from different methods (HER2 by IHC or by FISH; MMR by IHC or MSI by PCR).

So the results go in the SPHN result concepts, with the stained sample as the link.

### The SPHN lab concepts: Lab Test Event, Lab Test and Lab Result

SPHN records a laboratory result with three concepts. The molecular test concepts of the next section are built on them.

```
 Lab Test Event ── hasLabTest (1:n) ─► Lab Test ── hasResult (1:n) ─► Lab Result
   who, when, which sample               what was tested                the outcome
                                              ▲                               ▲
                                              │ subclass                      │ subclass
                                      sdpi:Molecular Test ── hasResult ─► sdpi:Molecular Test Result
```

| SPHN concept | Properties (SPHN 2027.1 pre-release) |
|---|---|
| **Lab Test Event**: one or more tests on a sample at a given time | lab test 1:n, sample 0:1, datetime 0:1, report datetime 0:1, administrative case 0:1, subject pseudo identifier 1:1, source system 1:n |
| **Lab Test**: one test | code 1:1 (LOINC or SNOMED CT), instrument 0:1 and test kit 0:1 (Lab Analyzer), result 1:n |
| **Lab Result**: one outcome | code 0:1, quantity 0:1, string value 0:1, numerical reference 0:1 (Reference Range or Reference Value) |

What SDPI adds:

| SDPI concept | Inherited | New in the subclass |
|---|---|---|
| Molecular Test | code, instrument, test kit, result (narrowed to Molecular Test Result) | description, sdpi:target, sdpi:biomarker feature code |
| Molecular Test Result | code (with a fixed value set), quantity, string value, numerical reference | sdpi:finding, sdpi:compartment, sdpi:cell type code, sdpi:subcellular location code |

What follows from the cardinalities:

* **The patient, the source system, the date and the sample are on the event only.** A test or a result is always reached through its Lab Test Event.
* **One event has at most one sample.** Results from two tissue sections need two events.
* **A Molecular Test has at most one target.** ER and PR are two Molecular Tests. They are usually on two sections, one per stain, and then also in two events.
* **One test can have several results**, e.g. PD-L1 in the tumor and in the immune cells: one Molecular Test Result per compartment.

Example, ER 90 % with strong staining:

1. **Staining**: input = the Tissue Section, with the ER antibody.
2. **Lab Test Event**: sample = the same Tissue Section, with the patient, the source system and the date of the reading.
3. **Molecular Test**: the LOINC code of the ER immunostain, target = the ER protein.
4. **Molecular Test Result**: quantity 90 %, code 260404005 \|Strong\|, compartment *Tumor*.

The staining and the event are not linked directly. They share the Tissue Section.

### Biomarker readouts: Molecular Test and Molecular Test Result (from SPO)

SPO already has concepts for this, and SDPI copies them as `sdpi:Molecular Test`, `sdpi:Molecular Test Result` and `sdpi:Variant Finding` (see [What SDPI took from SPO](#what-sdpi-took-from-spo-and-how)). The first proposal was the generic SPHN Lab Test / Lab Result; the SPO concepts are better because they add a **target** and a **biomarker feature code**, and their result codes already cover IHC readouts.

`sdpi:Molecular Test` is a subclass of SPHN Lab Test, "lab test for characterizing molecular features", meaning binding 396927009 |Molecular testing, diagnostic (procedure)|:

| Property | Type | Card. | Value set / notes |
|---|---|---|---|
| code (inherited) | Code | 1:1 | LOINC; if no LOINC code exists, SNOMED CT 15220000 \|Laboratory test (procedure)\| |
| instrument, test kit (inherited) | Lab Analyzer | 0:1 | |
| description | string | 0:1 | |
| sdpi:biomarker feature code | Code | 0:1 | NCIT: descendant of C16342 \|Biomarker\|, C48189 \|Genomic Instability\|, C136712 \|Mismatch Repair Deficiency\|, C17248 \|Genetic Variation\|; SNOMED CT: descendant of 259672007 \|Biochemical tumor marker (substance)\| |
| sdpi:target | Gene; Variant Descriptor; Protein | 0:1 | one Molecular Test per target |
| result (inherited) | sdpi:Molecular Test Result | 1:n | |

`sdpi:Molecular Test Result` is a subclass of SPHN Lab Result, with quantity, string value, numerical reference, `sdpi:finding` (Variant Finding, 0:n), `sdpi:compartment`, `sdpi:cell type code` and `sdpi:subcellular location code` (see [Compartment, cell population and subcellular location](#compartment-cell-population-and-subcellular-location)), and a code with this value set:

* SNOMED CT: 75540009 High, 62482003 Low, 82334004 Indeterminate, 260385009 Negative, 10828004 Positive, 42425007 Equivocal, 52101004 Present, 2667000 Absent, 11896004 Intermediate, 260408008 Weakly positive, 419984006 Inconclusive, 260407003 Weak, 1255665007 Moderate, 260404005 Strong;
* NCIT: C177696 Wildtype Finding, C44281 Failed, C48661 Not Identified.

Examples:

| Readout | Molecular Test | Molecular Test Result |
|---|---|---|
| ER 90 %, strong | LOINC code for estrogen receptor by immune stain; target ER protein | quantity 90 %; code 260404005 Strong |
| HER2 2+ (equivocal) | LOINC code for HER2 by immune stain; target HER2 (ERBB2) | code 42425007 Equivocal; the score 2+ as an Assessment (see below) |
| MLH1 lost | target MLH1; biomarker feature code under C136712 Mismatch Repair Deficiency | code 2667000 Absent |
| MSI-high | biomarker feature code under C48189 Genomic Instability | code 75540009 High |
| BRAF V600E by mutation-specific IHC | target Variant Descriptor BRAF V600E | code 10828004 Positive |

LOINC has many tissue immunostain tests named "… Ag [Presence] in Tissue by Immune stain" and similar; use them as the test code where they exist.

The **Lab Test Event** (SPHN) holds the test(s) and points to the sample: the stained Tissue Section. That is the link between the result and the staining.

Unlike SPO, the `sdpi:Molecular Test` concept row has no cardinalities to Administrative Case, Subject Pseudo Identifier and Source System. This follows SPHN Lab Test, which has none either: a test is reached through its Lab Test Event. No separate event concept is needed, because the generic SPHN Lab Test Event excludes only the microbiology lab tests, so it accepts a Molecular Test.

#### Variant Finding

`sdpi:Variant Finding` (meaning binding 64195000 |Genetic variation (finding)|) is a variant that a molecular test found and reports with its result:

| Property | Type | Card. | Notes |
|---|---|---|---|
| sdpi:variant | Variant Descriptor | 1:1 | the variant, e.g. KRAS c.35G>A p.(Gly12Asp) |
| sdpi:allele frequency | Quantity (%) | 0:1 | the variant allele fraction (VAF) in the tested sample, not the population allele frequency |

Example: a KRAS test by PCR finds G12D at 35 %. That is a Molecular Test with target KRAS, and a Molecular Test Result with code 52101004 Present and a Variant Finding (G12D, 35 %).

Variants called from **sequencing data** do not use Variant Finding: they use the SPHN concepts Variant Descriptor and Genomic Variation (see [Molecular pathology linkage](#molecular-pathology-linkage)). The additional information of the Variant Finding row says this.

### Scores: SPHN Assessment

Named scoring systems are **assessments** with a defined scale, as SPHN does for tumor grade and stage: Allred score, H-score, HER2 score (0, 1+, 2+, 3+), PD-L1 TPS and CPS, Ki-67 index. Use SPHN Assessment with an Assessment Result (quantity or code), and link it to the test or the sample.

### Compartment, cell population and subcellular location

"Compartment" (tumor, immune, stromal) and "cell population" (e.g. macrophages) describe *where* a result was measured. They belong to the result, not to the staining: the same slide can give a PD-L1 result for tumor cells and one for immune cells. Neither SPHN 2027.1 nor SPO 2026.1 has a property for this, so SDPI adds three properties to `sdpi:Molecular Test Result`. The third one, the subcellular location, records *where in the cell* the marker was seen:

| Property | Type | Card. | Value set / notes |
|---|---|---|---|
| sdpi:compartment | qualitative | 0:1 | Tumor; Stroma; Immune Infiltrate. One result per compartment. |
| sdpi:cell type code | Code | 0:n | SNOMED CT, descendant of 362837007 \|Entire cell (cell)\|. Examples: 252987004 \|Tumor cell\|, 58986001 \|Macrophage\|, 56972008 \|Lymphocyte\|. 0:n because one result can count several cell populations together. |
| sdpi:subcellular location code | Code | 0:n | SNOMED CT, descendant of 67185001 \|Subcellular structure (cell structure)\|, or 28568005 \|Perinuclear region of cell\|. Recommended: 84640000 \|Nucleus\|, 62035001 \|Cytoplasmic matrix\|, 53982002 \|Cell membrane\|, 51374002 \|Cell membrane, apical aspect\|, 81377000 \|Cell membrane, basal aspect\|, 15982001 \|Nucleolus\|, 65251009 \|Golgi complex\|, 28568005 \|Perinuclear region of cell\|. 0:n because a marker can be nuclear and cytoplasmic, e.g. S100 or p16. |

* **Why a qualitative value set for the compartment:** SNOMED CT (CH 2025-12-07) has no generic concepts for the tumor, stroma or immune compartment. It has only organ-specific stroma, such as the stroma of the iris or the prostate, and anatomical compartments, such as muscle compartments.
* **Why 362837007 for the cell type:** the broader 4421005 \|Cell structure\| also contains parts of cells, such as the cell membrane and cell regions. 362837007 \|Entire cell\| contains only whole cells.
* **Subcellular location codes:** these are the IHC staining patterns (nuclear, cytoplasmic, membranous), coded as cell structures.
  * SNOMED CT has no concept for the cytoplasm as a whole, so 62035001 \|Cytoplasmic matrix\| stands for cytoplasmic staining.
  * 28568005 \|Perinuclear region of cell\| is not under 67185001, so the value set names it separately. It is needed for perinuclear dot-like staining, e.g. CK20 in Merkel cell carcinoma.
  * Pathologists sometimes call this the "compartment" too; in SDPI, `sdpi:compartment` is the tissue compartment only.
  * Whether the membrane staining is complete or incomplete belongs to the score, e.g. the HER2 score as an Assessment.

Examples:

* CD68 density in the tumor microenvironment is a Molecular Test with target CD68. Its Molecular Test Result has a quantity (cells/mm²), compartment *Stroma* and cell type 58986001 \|Macrophage\|.
* Nuclear β-catenin in a desmoid tumor is a Molecular Test with target CTNNB1. Its Molecular Test Result has code 10828004 \|Positive\|, cell type 252987004 \|Tumor cell\| and subcellular location 84640000 \|Nucleus\|.

Named scores (TPS, CPS, IC) remain SPHN Assessments. Their scoring system already fixes which cells are counted.


## Molecular pathology linkage

The marker-database proposal also asks whether molecular data and its link to the molecular specimen are covered. They are, by existing SPHN concepts:

| Need | SPHN concept |
|---|---|
| KRAS, NRAS, BRAF variants | Genomic Variation, Variant Descriptor (with Gene) for sequencing; sdpi:Variant Finding for a variant reported by a molecular test |
| copy number | Copy Number Variation |
| NGS, RNA sequencing, DNA methylation | Sequencing Assay; its code (EFO / OBI) says which kind |
| link to the molecular specimen | Sequencing Assay `sample`; Sample Processing input → output (e.g. block → DNA extract); Sample `shared identifier` |
| MSI status | Molecular Test Result or Assessment Result |

Flags such as "molecular data available" or "NGS data available" are **not needed**: the existence of a Sequencing Assay or a Data File for the sample is the answer. This follows SPHN, which has no boolean datatype and expresses yes/no by whether an object exists.


## What SDPI took from SPO, and how

| SDPI concept / property | SPO source | Changes |
|---|---|---|
| sdpi:Antibody (concept and all properties) | spo:Antibody | clone added; description typo fixed ("binds against other specific molecules") |
| sdpi:Marker Panel (concept and all properties) | spo:Marker Panel | typos fixed ("identifying", "the panel"); "antibody panel" → "marker panel" |
| sdpi:hasAntibody | spo:hasAntibody | also used on Staining |
| sdpi:hasMarkerPanel | spo:hasMarkerPanel | used on Staining (in SPO it is on the assays) |
| sdpi:hasTarget | spo:hasTarget | also used on Probe |
| sdpi:hasVendorName | spo:hasVendorName | also used on Probe |
| sdpi:hasReactiveOrganism, sdpi:hasClonalityCode, sdpi:hasLotNumber | spo: properties of the same name | none |
| sdpi:Molecular Test, sdpi:Molecular Test Result (concepts and all properties) | spo:Molecular Test, spo:Molecular Test Result | no cardinalities to case, subject and source system on Molecular Test (as SPHN Lab Test) |
| sdpi:Variant Finding (concept and all properties) | spo:Variant Finding | note on when to use it (not for sequencing data) |
| sdpi:hasBiomarkerFeatureCode, sdpi:hasFinding, sdpi:hasVariant, sdpi:hasAlleleFrequency | spo: properties of the same name | none |
| sdpi:Probe | modeled after spo:Antibody | new concept |

How the source is marked: every row of a copied concept has in **additional information** "source: SPO 2026.1, spo:… (full SPO IRI)". The concept rows add "to be replaced by an SPHN concept if … is added to the SPHN core".

IRIs: SPO's own properties became `sdpi:` IRIs (`https://biomedit.ch/rdf/sphn-schema/sdpi/2027/2#hasTarget`, …). SPHN properties (type code, product code, identifier, organism, code, description, quantity, result, …) keep their SPHN IRIs, with the SPHN 2027.1 version instead of SPO's 2026.1.

### Why copies and not the SPO concepts themselves

* The SPHN documentation for project-specific schemas describes **one project prefix** next to `sphn` in the Metadata sheet, and reuse only of SPHN concepts. Reusing concepts of another project is not described.
* Even if Dataset2RDF accepted `spo:` rows in the SDPI workbook, it would **define** `spo:Antibody` again inside the SDPI schema. Two schemas would define the same IRIs; when SPO changes them in a new release, a data set that loads both schemas contradicts itself. Only SPO should define `spo:` IRIs.
* Importing the SPO schema would make SDPI depend on another project's release cycle.

The copies are a temporary solution until the concepts are in the SPHN core (next chapter).

### Release convention (also from SPO)

In SPO, **every row of a concept has the release of the concept**, including reused SPHN properties and rows inherited from an SPHN parent (checked for all 161 property rows of the SPO concepts). This matches the workbook Guideline: the release is the dataset version in which the concept or property "was released or last updated". SDPI follows this: all SDPI rows have release 2027.2.


## SPHN should add these SPO concepts to its core

Antibody, Marker Panel and Probe are **not oncology-specific**. Antibodies are used in pathology, immunology, hematology, research assays and flow cytometry; probes in cytogenetics and infectious disease. Molecular Test and Molecular Test Result are general biomarker concepts. Today:

* SPO defines Antibody, Marker Panel, Molecular Test, Molecular Test Result and Variant Finding;
* SDPI copies all five, and defines Probe;
* a third project needing antibodies would make a third copy.

The SPHN documentation names the route for this: send a change request to the SPHN FAIR data team; "SPHN can coordinate an extension to the SPHN Dataset if needed".

What to request:

| Concept | Why in the core |
|---|---|
| Antibody, including **clone** | reagent of IHC, IF, flow cytometry, imaging mass cytometry; the clone is needed for companion diagnostics |
| Marker Panel | multiplex panels in pathology and research |
| Probe | the ISH counterpart of Antibody; FISH is also used in cytogenetics |
| Molecular Test, Molecular Test Result, Variant Finding (or the target and biomarker feature code on SPHN Lab Test) | biomarker results in every disease area |
| Staining (as a Sample Processing) | general laboratory process; SPHN already has a staining method code in microbiology |

Migration when SPHN adds them:

1. SDPI replaces `sdpi:Antibody`, `sdpi:Marker Panel`, `sdpi:Probe` by the SPHN concepts (the additional information already says so).
2. SPO does the same for its concepts.
3. Data converted with the SDPI or SPO concepts can be mapped one-to-one, because the properties are the same.

The other SDPI requests have already been sent to SPHN: the primary container and fixation type value sets, and the units `{propcounts}` and `{propcounts}/s`. This request can be sent together with the question to SPHN whether a project can reuse concepts of another project.


## Pathology Image Digitization (SPO) vs Whole Slide Imaging Series (SDPI)

SPO has a concept for the scanned slide too: `spo:Pathology Image Digitization`, "digital imaging of pathology slides". It overlaps with the SDPI Whole Slide Imaging Series.

| | spo:Pathology Image Digitization | sdpi:Whole Slide Imaging Series |
|---|---|---|
| parent | SPO Concept | SPHN Imaging Series |
| what it is | the act of digitizing a slide, with its files | one DICOM series of a slide scan |
| link to the slide | `sample` 1:1, directly to the Sample | `hasSlide` → Histology Slide → `hasSample` → Tissue Section |
| images | `data file` 1:n (EDAM image formats) | Whole Slide Imaging Frame per pyramid level, data file |
| datetime | 1:1 | start / end datetime |
| scanner details | none | medical device, modality SM, optical paths (illumination, lens, filter, wavelength), focus method, extended depth of field |
| report | `report` string 0:1 | none |
| SOP | 0:n | none |

Both describe the same scan, at different levels of detail:

* SPO: "this sample was scanned, here are the files", without image structure. It fits non-DICOM scanners (proprietary formats such as SVS, MRXS, NDPI).
* SDPI: the full DICOM structure, as produced by DICOM2SPHN from VL Whole Slide Microscopy images.

Recommendation:

1. **Coordinate with SPO** so the same scan is not described in two unconnected ways when SPO and SDPI data are combined.
2. **At least document the mapping**: Pathology Image Digitization `sample` = the sample on the slide of the Whole Slide Imaging Series; `datetime` = series start datetime; `data file` = the series' data files.
3. **Longer term**, one of:
   * SDPI links the series to a Pathology Image Digitization (event) when both exist;
   * or SPHN takes a general "slide digitization" concept into the core, with the Whole Slide Imaging Series as the detailed DICOM description.
4. Consider whether the SDPI series also needs a direct link to the **sample** (as SPO has), for slides without a recorded Histology Slide.


## The pathology marker database

VK's email proposes "a controlled IHC ontology rather than a flat marker list", with a recommended structure per marker and a core list of about 150 markers in eight groups:

* A. broad lineage (AE1/AE3, CD45, SOX10, …)
* B. carcinoma subtyping / site of origin (CK7, CK20, GATA3, TTF1, …)
* C. neuroendocrine (INSM1, synaptophysin, …, Ki-67)
* D. melanocytic (Melan-A, HMB45, PRAME, …)
* E. hematolymphoid (CD20, CD3, BCL2, EBER, …)
* F. sarcoma / mesenchymal (DOG1, STAT6, MDM2, …)
* G. molecularly informative IHC (MMR proteins, p53, BAP1, IDH1 R132H, …)
* H. predictive biomarkers (HER2, ER, PR, PD-L1, ALK, NTRK, …)

and a chain *marker → clone → assay → specimen → tumor entity → compartment → cell population → expression → scoring system → clinical role*.

### Two kinds of information

Most of the proposed fields describe **the marker in general**, not a patient sample:

| Field | Kind | Where |
|---|---|---|
| marker, target / protein | identity | patient data: Antibody / Probe **target** (UniProtKB, HGNC, Variant Descriptor) |
| clone, platform | identity of the reagent and assay | patient data: Antibody **clone**, vendor, product code; Staining **medical device** |
| scoring, interpretation, expression | result of one test | patient data: Molecular Test Result, Assessment |
| compartment, cell population | where a result was measured | patient data: Molecular Test Result **compartment**, **cell type code** and **subcellular location code** |
| diagnostic category, primary use, organ system, tumor entities, clinical relevance, evidence level | **knowledge about the marker** | **marker database** |
| typical scoring system, interpretation categories | knowledge | marker database (which scoring applies to which marker) |

So the marker database is **not part of the SPHN schema**. It is a reference resource next to it, like a terminology. Patient data refers to markers only by their codes; the database adds the knowledge.

### What should be in it

One entry per marker (target), with:

| Column | Example (MLH1) | Notes |
|---|---|---|
| marker name | MLH1 | the name pathologists use |
| synonyms | MutL homolog 1 | for search and text mining |
| target type | protein | protein, gene, variant, RNA, histone modification |
| target code | UniProtKB P40692 | the key used in patient data |
| gene | HGNC:7127 (MLH1) | always, also for protein targets |
| variant | Variant Descriptor, if mutation-specific | e.g. BRAF V600E, IDH1 R132H |
| group | G. molecularly informative IHC | VK's groups A–H; a marker can be in several groups |
| diagnostic category | DNA mismatch repair | |
| primary use | predictive / diagnostic | diagnostic, predictive, prognostic, research |
| organ systems | GI, endometrium | |
| tumor entities | colorectal carcinoma, endometrial carcinoma | ideally coded (ICD-O-3, OncoTree, which SPHN Oncology Diagnosis uses) |
| scoring system | retained vs lost | links to the result codes (Present / Absent) |
| interpretation categories | retained / loss / equivocal | |
| compartment | tumor | tumor, immune, stromal |
| clinical relevance | MSI / MMRd, immunotherapy | |
| evidence level | guideline-established | guideline-established, established, exploratory |
| assay types | IHC | IHC, IF, ISH, … |

And a second table **per reagent** (clone):

| Column | Example |
|---|---|
| target code | UniProtKB P40692 |
| clone | ES05 |
| clonality | monoclonal |
| host | mouse |
| vendor, catalog number, RRID | from the vendor datasheet and the Antibody Registry |
| platforms | Ventana, Leica, Dako |
| companion diagnostic | yes / no, for which therapy (e.g. PD-L1 22C3) |

The marker HER2 shows why both tables are needed: the marker entry says "predictive, breast and gastric cancer, score 0–3+"; the reagent entries list the clones (e.g. 4B5) and their approved use.

### How to create it

1. **Start from VK's list** (groups A–H): one row per marker.
2. **Map every marker to codes:** HGNC symbol and ID for the gene, UniProtKB accession for the protein (human, reviewed entries), Variant Descriptor for mutation-specific antibodies. Check CD names and synonyms carefully (e.g. CD56 = NCAM1, Ki-67 = MKI67, EMA = MUC1).
3. **Add the knowledge columns** with a pathologist; mark the evidence level and the source (guideline, literature).
4. **Add reagents** from the clones used in the participating labs, with vendor datasheets and RRIDs.
5. **Choose a format:**
   * a CSV / spreadsheet for editing by pathologists;
   * converted to **SKOS** (RDF) for use with the SPHN RDF data: each marker a `skos:Concept`, the groups as `skos:Collection` or a `skos:broader` hierarchy, and the target code as a mapping (`skos:exactMatch` to the UniProt or HGNC IRI).
6. **Version it** (date or release number) and keep it in a repository, with a change log. Patient data does not depend on its version, because it only uses the external codes.

### Version 0.3 (draft, 2026-12-31)

Steps 1 and 2 are done, as a spreadsheet: `SDPI-pathology-marker-database-v0.3.xlsx`. It is kept with the SDPI documents, outside this repository, together with CSV files of the Markers and Labels sheets. The documents that were sent to the SDPI team on 2026-12-31 describe version 0.2, with 107 markers.

* **Markers:** 130 in total, with ids `SDPI-MK-0001` to `SDPI-MK-0130`:
  * VK's 103 entries, merged into 93 markers;
  * CD68, from the worked example in the same email;
  * 13 markers from the DICOM test data, added in version 0.2: CD4, CD8a, CD11b, CD31, CD79a, CD163, E-cadherin, FOXP3, granzyme B, lamin B1, PCNA, PD-1 and PD-L2;
  * 23 often-used markers, added in version 0.3: 22 from the NordiQC marker list (CK5, CK19, EpCAM, CEA, claudin-4, AMACR, p16, calretinin, podoplanin, ERG, smooth muscle myosin, CD138, CD23, CD15, MYC, Ig kappa, Ig lambda, OCT3/4, SALL4, GFAP, folate receptor alpha and MTAP), and EGFR from the DICOM test data.

  The markers added in versions 0.2 and 0.3 are not in groups A–H.
* **Each marker has:**
  * its HGNC symbol, HGNC ID, gene name and UniProtKB accession, all checked against the HGNC REST service; all 133 different symbols are *Approved*. The four markers without a single gene (below) and CD15 are exceptions;
  * its groups A–H and the application text from the email (not for CD68 and the 36 added markers, which have no group);
  * HGNC aliases for text mining;
  * a mapping note.
* **Filled from the email only:** the primary use is set to *predictive* for group H, as the email asks. All other knowledge columns are empty, for the pathologists.
* **Other sheets:**
  * *Groups* (A–H);
  * *Panels*: the MMR panel, `SDPI-PN-0001`;
  * *Reagents*: MLH1 clone ES05 and CD68 clone KP1, the two clones named in the email;
  * *Labels*: a value set of 50 labels, ids `SDPI-LB-0001` and up, for the label of a staining (see [Fluorophore and chromogen](#fluorophore-and-chromogen)):
    * 8 chromogens, e.g. DAB, AEC, Fast Red TR, BCIP/NBT and silver for SISH;
    * 6 counterstains, e.g. hematoxylin, DAPI and Hoechst;
    * 33 fluorophores: FITC, TRITC, Texas Red, PE and APC, the Alexa Fluor and Cy dyes, the Opal dyes for multiplex IF, the Spectrum FISH labels and quantum dots;
    * 3 haptens for ISH probes: digoxigenin, biotin and DNP.

    Each label has its SNOMED CT, NCIT and ChEBI codes, checked on 2026-12-20, and a recommended code: SNOMED CT if it exists (12 labels), else NCIT (3), else ChEBI (20). 15 labels have no code in any of the three: AEC, Permanent Red, APC, Alexa Fluor 750, and the vendor Opal and Spectrum dyes. The excitation and emission maxima are left empty, to be filled in from vendor data; they are needed to link a label to an Optical Path. The sheet is also saved as a separate CSV.
* **Need a decision:**
  * markers without a single gene: AE1/AE3 and OSCAR (keratin cocktails), H3K27me3 (a histone modification) and EBER (viral RNA, detected by ISH);
  * CD15, a carbohydrate and not a protein, so it has no gene or protein code; Ig lambda, which has four genes and four UniProtKB accessions;
  * isoform-specific markers: p40, Claudin 18.2 and FGFR2b;
  * the mutation-specific antibodies IDH1 R132H, H3 K27M and BRAF V600E, which map to a Variant Descriptor in SDPI data.

### How to use it

* **Queries:** "all IHC results for markers of group G" = join the Molecular Test target (UniProt / HGNC code) with the database. The patient data does not need to store the group.
* **Panel definitions:** a diagnostic panel (e.g. the MMR panel MLH1, PMS2, MSH2, MSH6) is a list in the database; a Marker Panel in the data can refer to it by identifier.
* **Data entry and validation:** pick lists for marker and clone in a lab system; checks that a result code fits the marker's scoring system.
* **Interpretation:** show the clinical relevance and evidence level next to a result.
* **Text mining** of pathology reports: the synonyms map free-text marker names to codes.
* **Analysis:** group results by clinical role (predictive vs diagnostic) or organ system.

### Who maintains it

The database is a project resource (SDPI or a pathology working group), not an SPHN release. If it becomes generally useful, it could be offered to SPHN or SPO as a shared terminology, like the value sets SPHN distributes for other areas.


## Comparison with HL7 FHIR

**Yes, it is worth comparing with FHIR**, as a check and not as the design driver. SPHN is the target model here, but data will be exchanged with systems that speak FHIR, and a model that maps cleanly to FHIR is easier to fill and to export. This comparison is from the FHIR R4 and R5 core resources; check the details against the current specification and against pathology implementation guides (e.g. the IHE PaLM Anatomic Pathology Structured Report, which has a FHIR profile set) before relying on it.

| SDPI / SPHN | FHIR | Notes |
|---|---|---|
| Tissue Block, Tissue Section (Sample) | `Specimen`; `Specimen.parent` for section → block | direct |
| Histology Slide | `Specimen.container` (R4) or a `Device` (R5 `Specimen.container.device`) | container type 433466003 Microscope slide |
| Staining | `Specimen.processing`: `procedure` (R4) / `method` (R5) = the staining code; `additive` = the reagents; `time[x]` | direct; the same SNOMED CT procedure codes |
| Staining predecessor (sequential staining) | order of the `Specimen.processing` entries and their times | no explicit link |
| Antibody | no dedicated resource: `Substance` (code, identifier for catalog number) as `processing.additive`, or `Device` for an IVD reagent | **gap**: clone, clonality, host and target need extensions |
| Probe | as Antibody | same gap |
| Marker Panel | several `additive` entries, or a `Substance` with ingredients (R5) | no direct equivalent |
| Fluorophore / chromogen | `Substance` as an additive | |
| Whole Slide Imaging Series | `ImagingStudy.series` with modality SM; `ImagingStudy.series.specimen` → the Specimen | direct |
| Molecular Test + Result | `Observation`: `code` (LOINC), `value[x]` (Quantity or CodeableConcept), `specimen`, `method`, `interpretation`, `component` for several values | direct; the target can be expressed by the LOINC code or an extension |
| Assessment (Allred, CPS, …) | `Observation` with the score as value, `derivedFrom` the readouts | direct |
| results of one case together | `DiagnosticReport` | SPHN has no report concept for this |
| genomic variants | the HL7 Genomics Reporting implementation guide | as SPHN Variant Descriptor |

Conclusions:

* **The process and result parts map well**: Specimen, Specimen.processing, Observation and ImagingStudy cover Staining, the results and the image, with the same SNOMED CT and LOINC codes. Keeping SNOMED CT codes (and not only free text) pays off here, as for the focus method and the primary container.
* **The reagent part is where SDPI is richer than FHIR core**: FHIR has no antibody or probe resource, so clone, clonality and target need extensions or a profile. This is a further reason to keep these properties well-defined in SPHN.
* **A FHIR mapping table** (SDPI property → FHIR element) would be a useful addition once the model is stable, and a basis for an export.


## DICOM

The DICOM Specimen module of a whole-slide image describes the preparation of each specimen on the slide in the **Specimen Preparation Sequence** (0040,0610), as coded steps (sampling, processing, embedding, fixation, staining) with the substances used. This fits the model:

* each specimen in the Specimen Description Sequence → a Tissue Section (Sample);
* each staining step → an `sdpi:Staining` with that section as `input`, and the stain substances as code, Antibody or Probe;
* the steps' order → `predecessor`.

How much of this is filled in differs a lot between files (checked in December 2026, details in the [implementation brief](SDPI-Implementation-Brief.md#what-the-files-fill-in)):

* **WG-26 connectathon data**: 121 of the 269 series with `VOLUME` images have preparation steps, mostly with hematoxylin and eosin. No file names an antibody or a probe.
* **Some collections of the NCI Imaging Data Commons** have more: CGCI slides give the immunostain or the EBER probe as a LOINC code, and HTAN-HMS slides give the antibody (RRID), clone, manufacturer, dilution and fluorophore per channel. HTAN-WUSTL slides are multiplexed too (28 channels per series in `HTA12_1`); 9 of the channels name the antibody as an NCIt or SNOMED CT substance, without a product. All instances of these three patients were read in step 10; of the other collections only one slide per type was read. See [Other IDC collections](SDPI-Implementation-Brief.md#other-idc-collections).

What a LIS fills in is not known; no LIS data was checked. See [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md) for the other WSI attributes.

**From the DICOM stain substance to the Staining code** (implemented in DICOM2SPHN on 2026-12-22). DICOM gives the stain as a substance (CID 8112 "Specimen Stain", 217 SNOMED CT substances), the Staining *code* is a procedure. DICOM's own list of staining procedures (CID 8130 "Staining Protocol") has only 3 codes. So DICOM2SPHN maps the substance to the SNOMED CT staining method of the same name: 191 of the 217 substances have one under 127790008 (e.g. 406951002 silver stain → 117041003 \|Silver stain method\|, 12710003 hematoxylin → 406866000 \|Hematoxylin stain method\|). Hematoxylin together with an eosin gives 104210008 \|Hematoxylin and eosin stain method\|, Wright stain together with Giemsa stain 104215003 \|Wright-Giemsa stain method\|. The other cases give no code: several substances that are not H&E or Wright-Giemsa, the 26 substances without a method of the same name (e.g. alcian blue 8GX, Luxol fast blue, Prussian blue, Van Gieson), and texts. Without such a substance, the Staining Technique of the step (SCT 703857004, e.g. 406858009 \|Fluorescent stain method\|) is the code, and an immunostain gives 13269000 \|Immunocytochemical stain\|: a fixed list of LOINC "... Ag Immune stain" codes, two private codes of the CGCI files and UMLS C4317108 \|Immunohistochemical stain\|, also when the marker has no target in the marker table (since 2026-12-31). An EBER probe gives no code: SNOMED CT has no procedure for CISH, and the file does not say which technique was used. A step whose only substance is SCT 262001002 \|None used\| (an unstained slide) gives no Staining.

**From the DICOM staining step to the Antibody** (implemented in DICOM2SPHN on 2026-12-23). A staining step gets an Antibody when it names an antibody product (an RRID, or an NCIt or SNOMED CT antibody substance) or an immunostain in "Using substance", or an antibody as a text in "Using substance" with a Clone other than `NA` (since 2026-12-31, as in the multiplex IHC series of `HTA9_1`), and its marker is in a fixed **marker table** in `data_converter.py`. The marker always comes from a code, never from the text. The table maps the codes of the files (SNOMED CT, NCIt, UMLS, LOINC, FMA and one private code) to the UniProtKB accession of the reviewed human protein, the *target* (an SPHN Protein). It has 39 markers: 15 accessions come from the marker database v0.1, 13 were looked up in UniProtKB on 2026-12-23, checked at UniProt and approved by the user on 2026-12-31. 11 more were added on 2026-12-31 for the new IDC slides (6 from the marker database v0.2, 5 from UniProtKB, all approved by the user). It is in the code, not read from the marker database, because the database is a draft outside the repository that pathologists have not reviewed. The clone, the vendor name and the catalog number are filled when the file gives them. `NA` and `polyclonal` are not stored as the clone. MOC-31 and Ber-EP4, two clones against EpCAM, are given only by the code of the immunostain; that code gives the clone, so that the two antibodies stay two objects. Not filled: the type code, the clonality, the organism and the reactive organism (no file gives them as a code). No Antibody for secondary antibodies (their "component" is the protein of an animal), DNA (Hoechst has an RRID), cytokeratin cocktails, collagen type IV, double-stranded DNA (an anti-ds DNA antibody), p40 (the ΔNp63 form of p63: with the target p63 it would become one object with the p63 antibody), an immunostain that names no marker (UMLS C4317108), markers that are not in the table (e.g. CD45RA and CD45RO, which are isoforms of CD45; they are not mapped to CD45, because without a product, clone or vendor the three antibodies would become one object, see open point 10), and steps that name a marker but no antibody. The fluorophore, channel, cycle and dilution are not stored: SDPI has no property for them (see [Fluorophore and chromogen](#fluorophore-and-chromogen)). Probes and marker panels are not built. See [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn).


## Open points

| # | Point | With |
|---|---|---|
| 1 | Request a SNOMED CT procedure code for CISH | SNOMED International (via the Swiss NRC) |
| 2 | Request generic probe-type concepts (break apart, dual fusion, enumeration, …), so the qualitative Probe type can become a type code | SNOMED International, NCI EVS |
| 3 | Request Antibody (with clone), Marker Panel, Probe, Molecular Test (with Result and Variant Finding) and Staining in the SPHN core | SPHN FAIR data team |
| 4 | Ask SPHN whether a project schema can reuse another project's concepts | SPHN FAIR data team |
| 5 | Align Pathology Image Digitization and Whole Slide Imaging Series | SPO, SDPI |
| 6 | Fluorophore / chromogen and the link to the Optical Path (options B and C in [Fluorophore and chromogen](#fluorophore-and-chromogen)). DICOM has no such link. For the codes: SNOMED CT and NCIT have only a few; ChEBI has most (DAB, DAPI, FITC, Cy3/Cy5, Alexa Fluor 488) but is no SPHN coding system. Decide: add ChEBI to SDPI, or request the codes from SNOMED International | SDPI; SNOMED International for the codes |
| 7 | Marker database: draft v0.3 built from VK's list, the DICOM test data and the NordiQC marker list (130 markers with HGNC and UniProtKB codes, see [Version 0.3](#version-03-draft-2026-12-31)). Next: pathologists review the mapping and fill in the knowledge columns and the reagents | SDPI, pathologists |
| 8 | FHIR mapping table once the model is stable | SDPI |
| 9 | Ask SPO to add a clone to spo:Antibody (until the SPHN core has it) | SPO |
| 10 | May the *target* of an Antibody be a UniProtKB isoform? CD45RO is P08575-4; CD45RA has no single exact isoform. Until then DICOM2SPHN writes no Antibody for CD45RA and CD45RO | SDPI |


## See also

* [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md): the DICOM whole-slide image and its mapping to SPHN and SDPI
* [Sample-Processing.md](Sample-Processing.md): SPHN Sample Processing, predecessors and their implementation in DICOM2SPHN
* SPO dataset 2026.1: [SPO-2026-1-dataset.xlsx](https://git.dcc.sib.swiss/project-space/spo/rdf-schema/-/blob/main/version-2-release-2026-1/dataset/SPO-2026-1-dataset.xlsx?ref_type=heads), schema documentation [biomedit.ch/rdf/sphn-schema/spo](https://www.biomedit.ch/rdf/sphn-schema/spo)
* SPHN documentation for project-specific schemas: [sphn-semantic-framework.readthedocs.io](https://sphn-semantic-framework.readthedocs.io/en/latest/user_guide/project_schema_generation.html)
