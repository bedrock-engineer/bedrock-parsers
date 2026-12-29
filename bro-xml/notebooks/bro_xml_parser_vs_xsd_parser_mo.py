# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo>=0.26.1",
#     "bro-xml-parser",
#     "lxml>=6.0",
#     "polars[pyarrow]>=1.30",
# ]
#
# [tool.uv.sources]
# bro-xml-parser = { path = "../python-parser", editable = true }
# ///

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")

with app.setup:
    import json
    import re
    import subprocess
    import tempfile
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from urllib.request import urlopen

    import bro_xml_parser
    import marimo as mo
    import polars as pl
    from lxml import etree


@app.cell(hide_code=True)
def _():
    mo.md("""
    # `bro_xml_parser`'s objects compared to `xsd-parser`'s

    [`xsd-parser`](https://github.com/Bergmann89/xsd-parser) is a Rust library that turns an XSD into Rust code: a struct for every type in the XSD, and the code to read a file into those structs and to write it again. This notebook makes that Rust code from BRO's XSDs, reads the test files of this repo with it, and compares the result with `bro_xml_parser`.

    `xsd-parser` makes objects, not tables. So this compares it with our objects, the ones that the object schema describes.
    """)


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Make the Rust code

    This needs [Rust](https://rustup.rs/) on your computer. The next cells make a program that writes the Rust code, and a program for each version of a BRO XSD that reads files with that code. They are in `.cache/xsd-parser` of this repo. **The first run takes about six minutes**, nearly all of it to compile the code of BHR-GT and BHR-G. After that it takes seconds.

    With its default settings `xsd-parser` stops on BRO's XSDs, or makes code that doesn't compile. The comments below say what each setting is for. The two repairs at the end are for the same problem: BRO narrows down types of GML and of O&M, and `xsd-parser` then keeps the old attribute or element next to the new one.
    """)


@app.cell
def _():
    GENERATE = """
    use xsd_parser::{config::*, models::meta::MetaTypeVariant, models::schema::xs::FormChoiceType, *};

    fn main() -> Result<(), Box<dyn std::error::Error>> {
        let [_, xsd, namespace, file] = std::env::args().collect::<Vec<_>>().try_into().unwrap();
        let namespace = Namespace::from(namespace.into_bytes());

        let mut config = Config::default()
            .with_schema(Schema::Url(xsd.parse()?))
            .with_namespace(b"message", namespace.clone())
            // only what is in a file that you download, not the other messages
            .with_generate([(IdentType::Element, namespace, "dispatchDataResponse")])
            .with_quick_xml()
            // names that would otherwise be the same: of types in two XSDs, of a type and an element,
            // and of a type and something of Rust itself (`Result`, `Text`)
            .with_generator_flags(GeneratorFlags::USE_MODULES)
            .with_generator_flags(GeneratorFlags::BUILD_IN_ABSOLUTE_PATHS)
            .with_generator_flags(GeneratorFlags::ABSOLUTE_PATHS_INSTEAD_USINGS)
            .with_type_postfix("Kind")
            .with_element_type_postfix("Inline")
            // elements that are empty, with `xsi:nil`
            .with_nillable_type_support()
            // text in an element that is for other elements. Without these three, measurements
            // such as those of an FRD are left out without a warning, or are an error
            .with_mixed_type_support()
            .with_any_type_support()
            .with_generator_flags(GeneratorFlags::FLATTEN_STRUCT_CONTENT)
            // `gco:CharacterString`, which can also be a `gmd:CI_RoleCode`
            .with_optimizer_flags(OptimizerFlags::CONVERT_DYNAMIC_TO_CHOICE);
        config.parser.resolver = vec![Resolver::Web];

        let schemas = exec_parser(config.parser)?;
        let mut types = exec_interpreter(config.interpreter, &schemas)?;
        for meta in types.items.values_mut() {
            match &mut meta.variant {
                // `codeSpace` and `uom`, once from GML and once from BRO: keep the last one
                MetaTypeVariant::ComplexType(complex) => {
                    let mut names = std::collections::HashSet::new();
                    for i in (0..complex.attributes.len()).rev() {
                        let attribute = &complex.attributes[i];
                        if attribute.form == FormChoiceType::Unqualified
                            && !names.insert(attribute.ident.name.to_string())
                        {
                            complex.attributes.remove(i);
                        }
                    }
                }
                // the observations of a CPT, with all that O&M has and then again as BRO wants it
                MetaTypeVariant::Sequence(sequence) => {
                    let has = |name: &str| sequence.elements.iter().any(|e| e.ident.name.to_string() == name);
                    if has("om:OM_CommonProperties") {
                        sequence.elements.retain(|element| {
                            !["om:OM_CommonProperties", "result"].contains(&&*element.ident.name.to_string())
                        });
                    }
                }
                _ => {}
            }
        }
        let types = exec_optimizer(config.optimizer, types)?;
        let code = exec_generator(config.generator, &schemas, &types)?;
        let code = exec_render(config.renderer, &code)?;
        std::fs::write(file, quote::ToTokens::to_token_stream(&code).to_string())?;
        Ok(())
    }
    """

    READ = """
    #![recursion_limit = "256"]

    #[allow(warnings)]
    mod xsd {
        include!("xsd.rs");
    }
    use xsd_parser_types::quick_xml::{DeserializeSync, SerializeSync, SliceReader, Writer, XmlReader};

    // reads every XML file in a folder, and writes it as XML again and as the Rust objects
    fn main() -> Result<(), Box<dyn std::error::Error>> {
        for file in std::fs::read_dir(std::env::args().nth(1).unwrap())? {
            let file = file?.path();
            let xml = std::fs::read_to_string(&file)?;
            let mut reader = SliceReader::new(&xml).with_error_info();
            match xsd::message::DispatchDataResponse::deserialize(&mut reader) {
                Ok(object) => {
                    let mut writer = Writer::new(Vec::new());
                    object.serialize("dispatchDataResponse", &mut writer)?;
                    std::fs::write(file.with_extension("written"), writer.into_inner())?;
                    std::fs::write(file.with_extension("object"), format!("{object:#?}"))?;
                }
                Err(error) => std::fs::write(file.with_extension("error"), error.to_string())?,
            }
        }
        Ok(())
    }
    """
    return GENERATE, READ


@app.cell
def _():
    files = sorted((mo.notebook_dir().parent / "testdata").glob("*/*.xml"))

    def read_xml(file):
        # one test file has https in the namespaces of BRO, which are not those of the XSD
        return file.read_text("utf-8").replace(
            "https://www.broservices.nl/xsd/", "http://www.broservices.nl/xsd/"
        )

    # the version of the XSD that each file uses, such as dscpt/1.1
    versions = {
        file: re.search(r'"http://www\.broservices\.nl/xsd/(ds[^"]+)"', read_xml(file))[
            1
        ]
        for file in files
    }
    return files, read_xml, versions


@app.cell
def _(GENERATE, READ, files, versions):
    folder = mo.notebook_dir().parents[1] / ".cache/xsd-parser"

    def program(version):
        """The name of the program that reads the files of a version, such as dscpt_1_1."""
        return re.sub(r"\W", "_", version)

    def write_if_new(file, text):
        # cargo compiles again what has a new date
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists() or file.read_text("utf-8") != text:
            file.write_text(text, "utf-8")

    def write_package(name, code, dependencies):
        write_if_new(
            folder / name / "Cargo.toml",
            f'[package]\nname = "{name}"\nedition = "2021"\n[dependencies]\n{dependencies}',
        )
        write_if_new(folder / name / "src/main.rs", code)

    def generate(version):
        code = folder / program(version) / "src/xsd.rs"
        # again when the generator above has changed
        if not code.exists() or code.stat().st_mtime < _main.stat().st_mtime:
            registration_type = next(
                file.parent.name for file in files if versions[file] == version
            )
            schema = bro_xml_parser.object_schema(registration_type)
            messages = schema["bedrock:source"]["xsd"].rpartition("/")[2]
            subprocess.run(
                [folder / "target/debug/generate"]
                + [f"https://schema.broservices.nl/xsd/{version}/{messages}"]
                + [f"http://www.broservices.nl/xsd/{version}", code],
                check=True,
            )

    _versions = sorted(set(versions.values()))
    _names = [program(version) for version in _versions]
    write_if_new(
        folder / "Cargo.toml",
        f'[workspace]\nresolver = "2"\nmembers = {json.dumps(["generate", *_names])}\n'
        "[profile.dev]\ndebug = false\n",
    )
    write_package(
        "generate",
        GENERATE,
        'quote = "1"\nxsd-parser = { version = "=1.8.0", features = ["web-resolver"] }',
    )
    _main = folder / "generate/src/main.rs"
    for _name in _names:
        write_package(
            _name,
            READ,
            'xsd-parser-types = { version = "=0.4.0", features = ["quick-xml"] }',
        )
    subprocess.run(["cargo", "build", "-p", "generate"], cwd=folder, check=True)
    with ThreadPoolExecutor() as _threads:
        list(_threads.map(generate, _versions))
    _build = subprocess.run(["cargo", "build", "--workspace"], cwd=folder, check=True)
    return folder, program


@app.cell(hide_code=True)
def _():
    mo.md("""
    ## Read the test files with it

    Each program reads the files, writes the Rust objects as text, and writes them as XML again. `bro_xml_parser` then makes tables of the XML before and after. When those are the same, the Rust objects have every value that is in our tables.
    """)


@app.cell
def _(files, folder, program, read_xml, versions):
    def read_with_xsd_parser(file):
        """The Rust object as text, and the XML that `xsd-parser` writes of it."""
        with tempfile.TemporaryDirectory() as name:
            copy = Path(name) / file.name
            copy.write_text(read_xml(file), "utf-8")
            subprocess.run(
                [folder / "target/debug" / program(versions[file]), name], check=True
            )
            error = copy.with_suffix(".error")
            if error.exists():
                raise ValueError(f"{file.name}: {error.read_text('utf-8')}")
            return (
                copy.with_suffix(".object").read_text("utf-8"),
                copy.with_suffix(".written").read_text("utf-8"),
            )

    with ThreadPoolExecutor() as _threads:
        rust = dict(zip(files, _threads.map(read_with_xsd_parser, files)))
    return (rust,)


@app.cell
def _(files, folder, program, read_xml, rust, versions):
    def tables(xml):
        """Our tables of a text of XML, without the hash of the file itself."""
        made = bro_xml_parser.to_arrow([("file.xml", xml.encode())])
        return {name: rows for name, rows in made.items() if name != "source_file"}

    def rust_types(version):
        """The number of structs and enums, without those that only read or write."""
        code = (folder / program(version) / "src/xsd.rs").read_text("utf-8")
        names = re.findall(r"pub (?:struct|enum) (\w+)", code)
        return sum(
            not re.search("(Des|S)erializer(State)?$", name) for name in names
        ), len(code)

    counts = pl.DataFrame(
        [
            {
                "XSD": version,
                "test files": len(_files),
                "same tables": sum(
                    tables(read_xml(file)) == tables(rust[file][1]) for file in _files
                ),
                "Rust types": rust_types(version)[0],
                "Rust code (MB)": round(rust_types(version)[1] / 1e6, 1),
            }
            for version in sorted(set(versions.values()))
            for _files in [[file for file in files if versions[file] == version]]
        ]
    )
    return (counts,)


@app.cell
def _(files, read_xml, rust):
    def values(xml):
        """Every text and attribute in the XML with its path, and how often it is there."""
        found = Counter()
        for element in etree.fromstring(xml.encode()).iter(etree.Element):
            path = "/".join(
                etree.QName(step).localname
                for step in [*reversed(list(element.iterancestors())), element]
            )
            found[path, as_number(element.text or "")] += 1
            for name, value in element.attrib.items():
                found[f"{path}/@{etree.QName(name).localname}", as_number(value)] += 1
        return found

    def as_number(text):
        # `6.840` is the same value as `6.84`, also in a text with several numbers
        try:
            return tuple(float(part) for part in text.split())
        except ValueError:
            return " ".join(text.split())

    def differences():
        for file in files:
            before, after = values(read_xml(file)), values(rust[file][1])
            for change, only in (
                ("left out", before - after),
                ("added", after - before),
            ):
                for (path, value), times in only.items():
                    if value:
                        yield {
                            "change": change,
                            "BRO registration type": file.parent.name,
                            "last step": "/".join(path.split("/")[-2:]),
                            "value": str(value),
                            "times": times,
                        }

    changes = (
        pl.DataFrame(list(differences()))
        .group_by("change", "last step", "value", maintain_order=True)
        .agg(
            pl.col("BRO registration type").unique(maintain_order=True).str.join(", "),
            pl.col("times").sum(),
        )
        .sort("change", "times", descending=True)
    )
    return (changes,)


@app.cell(hide_code=True)
def _(changes, counts):
    mo.vstack(
        [
            mo.md(f"""
    ## Does the Rust code read everything?

    **Yes, with the settings and repairs above.** Our tables are the same before and after for {counts["same tables"].sum()} of the {counts["test files"].sum()} test files. So its objects have every value that is in our tables.

    Each XSD needs its own Rust code, of up to 8 MB. That is why it takes minutes to compile.
    """),
            counts,
            mo.md("""
    The XML that `xsd-parser` writes isn't literally the same. This is everything that differs, apart from the zeros at the end of a number (`6.840` becomes `6.84`). It adds the default value of attributes that aren't in the file, and leaves out the unit or code list of an element that is empty:
    """),
            mo.ui.table(changes, selection=None, page_size=40),
        ]
    )


@app.cell(hide_code=True)
def _(files, read_xml, rust):
    _file = next(file for file in files if file.name == "CPT000000179849.xml")

    def _show_xml(elements):
        """The elements as text, indented and without the declarations of the namespaces."""
        texts = []
        for element in elements:
            etree.indent(element)
            element.tail = None
            texts.append(etree.tostring(element, encoding="unicode"))
        return re.sub(r' xmlns(:\w+)?="[^"]*"', "", "\n\n".join(texts))

    _test = etree.fromstring(read_xml(_file).encode()).find(".//{*}dissipationTest")
    # only the start of the CSV
    _xml = re.sub(r"(:values>[^<]{60})[^<]*", r"\1...", _show_xml([_test]))

    # the types of a dissipation test, of which O&M and SWE have the rest
    with urlopen(
        "https://schema.broservices.nl/xsd/cptcommon/1.1/cptcommon.xsd"
    ) as _response:
        _types = etree.parse(_response).getroot()
    _xsd = _show_xml(
        _types.find(f"{{*}}complexType[@name='{name}']")
        for name in (
            "DissipationTestType",
            "DisObservationType",
            "DissipationTestResultType",
        )
    )

    _rust = re.search(
        r"^( +)DissipationTestTypeKind \{.*?^\1\}",
        rust[_file][0],
        re.DOTALL | re.MULTILINE,
    )
    _rust = re.sub(f"^{_rust[1]}", "", _rust[0], flags=re.MULTILINE)
    _rust = re.sub("^ +", lambda spaces: spaces[0][::2], _rust, flags=re.MULTILINE)
    _rust = re.sub(r'("[\d.,;-]{60})[\d.,;-]*"', r'\1..."', _rust)

    _schema = bro_xml_parser.object_schema("cpt")
    _ours = bro_xml_parser.Parser(_schema).parse(_file.read_bytes()).object
    _ours = _ours["conePenetrometerSurvey"]["dissipationTest"][0]
    _count = len(_ours["disResult"])
    _ours = json.dumps(_ours, indent=2)

    mo.vstack(
        [
            mo.md(f"""
    ## How the objects differ

    - **The Rust objects follow the XSD one to one**, with all its layers. The time of a dissipation test is in `om_common_properties.phenomenon_time.content.abstract_time_object.content.time_position.content`. In ours it is in `phenomenonTime.timePosition`.
    - **Measurements in CSV stay one text**, which you still have to split, and in which `-999999` means that there is no value. In ours they are a list of measurements with names.
    - **A location is a list of numbers**, in the order of its coordinate system: latitude first for ETRS89. Ours has `x`, `y` and `epsg`.
    - **The Rust code is for one version of an XSD.** A BHR-G of version 3.0 can't be read with the code for 3.1. Ours reads both with one object schema.
    - **The Rust code refuses a file with an element that isn't in the XSD.** Ours reads the rest, and gives a warning.
    - **The Rust code can write XML too.** Ours only reads.

    ### An example: one dissipation test

    This is the dissipation test of `{_file.name}`. Ours has all its {_count} measurements: scroll down in it to see them. In the XML and in Rust they are one text, of which this shows the start.
    """),
            mo.accordion(
                {
                    f"The XML, from `{_file.name}`": mo.md(f"```xml\n{_xml}\n```"),
                    "The XSD, from `cptcommon.xsd`": mo.md(f"```xml\n{_xsd}\n```"),
                },
                multiple=True,
            ),
            # not `mo.hstack`, in which the long lines of Rust push ours off the page
            mo.Html(
                '<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem">'
                + f"<div>{mo.md(f'**Rust**\n\n```rust\n{_rust}\n```').text}</div>"
                # as high as Rust, with a scroll bar for the rest
                + '<div style="contain: size; overflow: auto">'
                + mo.md(f"**Ours**\n\n```json\n{_ours}\n```").text
                + "</div>"
                + "</div>"
            ),
        ]
    )


if __name__ == "__main__":
    app.run()
