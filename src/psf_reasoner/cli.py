"""Typer command-line adapter."""

import json
from pathlib import Path
from typing import Annotated

import typer

from psf_reasoner.application.ports import StructureInputError
from psf_reasoner.bootstrap import create_default_runner
from psf_reasoner.schemas.inputs import (
    AnalysisRequest,
    LigandSpec,
    MutationSpec,
    PhenotypeSpec,
    StructureInput,
)

app = typer.Typer(
    name="psf",
    help="Bidirectional physical-structural-functional reasoning.",
    no_args_is_help=True,
)

StructureOption = Annotated[
    Path,
    typer.Option("--structure", exists=True, dir_okay=False, readable=True),
]
MutantStructureOption = Annotated[
    Path | None,
    typer.Option("--mutant-structure", exists=True, dir_okay=False, readable=True),
]
LigandOption = Annotated[str, typer.Option("--ligand", help="Ligand identifier.")]


@app.command()
def forward(
    structure: StructureOption,
    ligand: LigandOption,
    mutation: Annotated[str, typer.Option("--mutation", help="Mutation such as V82A.")],
    chain: Annotated[str | None, typer.Option("--chain")] = None,
    mutant_structure: MutantStructureOption = None,
) -> None:
    """Infer structural mechanisms and functions from a mutation."""
    request = _request(
        structure,
        ligand,
        mutation=mutation,
        chain=chain,
        mutant_structure=mutant_structure,
    )
    _write_report(request)


@app.command()
def reverse(
    structure: StructureOption,
    ligand: LigandOption,
    phenotype: Annotated[str, typer.Option("--phenotype")],
) -> None:
    """Infer candidate mechanisms and required evidence from a phenotype."""
    request = _request(structure, ligand, phenotype=phenotype)
    _write_report(request)


@app.command()
def analyze(
    structure: StructureOption,
    ligand: LigandOption,
    mutation: Annotated[str, typer.Option("--mutation")],
    phenotype: Annotated[str, typer.Option("--phenotype")],
    chain: Annotated[str | None, typer.Option("--chain")] = None,
    mutant_structure: MutantStructureOption = None,
) -> None:
    """Run both directions and check their consistency."""
    request = _request(
        structure,
        ligand,
        mutation=mutation,
        phenotype=phenotype,
        chain=chain,
        mutant_structure=mutant_structure,
    )
    _write_report(request)


@app.command("evaluate-mechanisms")
def evaluate_mechanisms(
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Where to write the JSON results."),
    ] = None,
) -> None:
    """Score the mechanism-note benchmark. Blank cases stay blank."""
    from psf_reasoner.evaluation.mechanism_benchmark import evaluate_dataset, write_results

    payload = evaluate_dataset()
    path = write_results(payload, output)
    typer.echo(
        json.dumps({"results": str(path), "metrics": payload["metrics_by_verification_status"]}, indent=2)
    )


def _request(
    structure: Path,
    ligand: str,
    *,
    mutation: str | None = None,
    phenotype: str | None = None,
    chain: str | None = None,
    mutant_structure: Path | None = None,
) -> AnalysisRequest:
    return AnalysisRequest(
        structure=StructureInput(path=str(structure)),
        mutant_structure=StructureInput(path=str(mutant_structure)) if mutant_structure else None,
        ligand=LigandSpec(identifier=ligand),
        mutation=MutationSpec(notation=mutation, chain=chain) if mutation else None,
        phenotype=PhenotypeSpec(name=phenotype) if phenotype else None,
    )


@app.command()
def batch(
    manifest: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
            help="Path to a JSON batch manifest file",
        ),
    ],
) -> None:
    """Run a batch of analyses from a JSON manifest file."""
    from psf_reasoner.application.batch_runner import BatchRunner
    from psf_reasoner.schemas.batch import BatchManifest

    data = json.loads(manifest.read_text())
    parsed = BatchManifest.model_validate(data)
    runner = BatchRunner(create_default_runner())
    result = runner.run(parsed)

    typer.echo(json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True))
    typer.echo(f"\n{result.succeeded}/{result.total} succeeded, {result.failed} failed")


def _write_report(request: AnalysisRequest) -> None:
    try:
        report = create_default_runner().run(request)
    except StructureInputError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from error
    typer.echo(json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True))


if __name__ == "__main__":
    app()
