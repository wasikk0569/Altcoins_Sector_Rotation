from crypto_rotation_data.cli import parser


def test_data_dir_is_accepted_before_or_after_subcommand() -> None:
    assert parser().parse_args(["--data-dir", "before", "inventory"]).data_dir.name == "before"
    assert parser().parse_args(["inventory", "--data-dir", "after"]).data_dir.name == "after"
