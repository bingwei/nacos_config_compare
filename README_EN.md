# Tool Purpose

When performing large system upgrades, there may be a large number of projects that need to be deployed, and the
associated Nacos configuration files also need to be upgraded accordingly.

However, due to significant differences in Nacos configuration files across different environments, a tool is needed to
help with comparison and generate corresponding replacement files, as well as difference files to assist with manual
inspection.

# Usage Instructions

## Environment Preparation

1. Prepare the [uv tool](https://docs.astral.sh/uv/)
2. Initialize environment: `uv venv`
3. Activate environment: `source venv/bin/activate`
4. Run `uv sync` to update dependencies

## Execute Data Comparison

0. Open the [nacos_compare_v3.py](file:///Users/aiden/wrk/opensource/nacos_compare/nacos_compare_v3.py) file and search
   for `# TODO`, modify according to your actual situation
1. Create [changed_app_list.txt](file:///Users/aiden/wrk/opensource/nacos_compare/doc/changed_app_list.txt) in the `doc`
   directory, containing the list of apps to be compared, with each app on a separate line
2. Place Nacos configuration files according to environments in the `test` and `dev` directories under `nacos_config`
3. Run `python nacos_compare_v3.py` to generate corresponding replacement files and difference files by comparing source
   environment Nacos configuration with target environment Nacos configuration
4. Generated replacement files and difference files will be saved in the `doc` directory without modifying the original
   Nacos configuration files

# Supported Features During Comparison

- Whether it's addition, modification, or deletion, all changes will be displayed, allowing comparison through
  before-modification (current dev state) and after-modification (current test state) views
- Currently config uses YAML format storage, and the difference comparison still uses YAML format for saving

# Content to Note During Comparison

1. Different environments use different domain names that need conversion, for
   example: `.test.micun.cn` -> `.dev.micun.cn`
2. Accounts also differ between environments. Fortunately, dev and test are consistent, but production is different, so
   for accounts, a `TODO: manual check` note is added for human judgment
3. Maintain original YAML order to avoid significant changes in order after saving that would prevent proper diff
4. Through recursion, check each leaf node to determine if the above conversions are needed
5. Generate diff files for manual comparison to verify if generated files meet expectations
6. Support retention of keys without values for placeholder purposes
7. Support generating new YAML files for targets that are empty
8. YAML files without differences will not generate replacement YAML files
