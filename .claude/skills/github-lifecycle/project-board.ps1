# Creates and syncs the "ValueMapper - Development Roadmap" GitHub Project. Safe to re-run.
#   -Action setup : project, fields, views, seed items from roadmap.json
#   -Action sync  : add new open issues, move items to PR Review / Done
# Needs the 'project' token scope in the ValueMapper-gh profile.
param([ValidateSet('setup', 'sync')][string]$Action = 'sync')

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:GH_CONFIG_DIR = "$env:LOCALAPPDATA\ValueMapper-gh"
Remove-Item Env:GH_TOKEN, Env:GITHUB_TOKEN, Env:GH_HOST -ErrorAction SilentlyContinue

$Org = 'Codomycel'
$Repo = 'Codomycel/ValueMapper'
$Title = "ValueMapper $([char]0x2014) Development Roadmap"

function Invoke-Gh {
    $out = & gh @args
    if ($LASTEXITCODE -ne 0) { throw "gh $($args -join ' ') failed" }
    $out -join "`n"
}

function Invoke-GhBody($body, $path) {
    $out = ($body | ConvertTo-Json -Depth 8 -Compress) | & gh api --method POST $path --input -
    if ($LASTEXITCODE -ne 0) { throw "gh api $path failed" }
    $out -join "`n" | ConvertFrom-Json
}

if ((Invoke-Gh api user --jq .login) -ne 'jeevasusej') { throw 'Wrong GitHub account' }

$project = (Invoke-Gh project list --owner $Org --limit 100 --format json | ConvertFrom-Json).projects |
    Where-Object { $_.title -eq $Title } | Select-Object -First 1
if (-not $project) {
    if ($Action -ne 'setup') { throw "Project '$Title' not found; run -Action setup" }
    $project = Invoke-Gh project create --owner $Org --title $Title --format json | ConvertFrom-Json
    $created = $true
}
$num = $project.number

function Get-Fields { (Invoke-Gh project field-list $num --owner $Org --limit 50 --format json | ConvertFrom-Json).fields }
function Get-Items { (Invoke-Gh project item-list $num --owner $Org --limit 500 --format json | ConvertFrom-Json).items }

$fields = Get-Fields
$items = @(Get-Items)

function Set-ItemField($itemId, $name, $value) {
    if (-not $value) { return }
    $field = $fields | Where-Object { $_.name -eq $name }
    if ($field.options) {
        $option = $field.options | Where-Object { $_.name -eq $value }
        if (-not $option) { throw "Field '$name' has no option '$value'" }
        $null = Invoke-Gh project item-edit --id $itemId --project-id $project.id --field-id $field.id --single-select-option-id $option.id
    } else {
        $null = Invoke-Gh project item-edit --id $itemId --project-id $project.id --field-id $field.id --text $value
    }
}

# Eligibility is written last: an item without it was left half-filled and is filled again.
function Set-RoadmapFields($itemId, $spec) {
    Set-ItemField $itemId 'Status' $spec.status
    Set-ItemField $itemId 'Roadmap Phase' $spec.phase
    Set-ItemField $itemId 'Priority' $spec.priority
    Set-ItemField $itemId 'Category' $spec.category
    Set-ItemField $itemId 'Dependencies' $spec.depends
    $eligibility = $spec.eligibility
    if (-not $eligibility) { $eligibility = 'Active' }
    Set-ItemField $itemId 'Execution Eligibility' $eligibility
}

if ($Action -eq 'setup') {
    $null = Invoke-Gh project link $num --owner $Org --repo $Repo

    $wanted = [ordered]@{
        'Roadmap Phase'         = (0..12 | ForEach-Object { "P$_" }) -join ','
        'Priority'              = 'Critical,High,Medium,Low'
        'Category'              = 'Automation,Performance,Feature,Reusability,Documentation,Testing,MCP,Correctness,API Consistency'
        'Execution Eligibility' = 'Active,Deferred,Requires Verification'
        'Dependencies'          = ''
    }
    $optionQuery = 'query($id:ID!){node(id:$id){... on ProjectV2SingleSelectField{options{id name color description}}}}'
    $updateQuery = 'mutation($f:ID!,$o:[ProjectV2SingleSelectFieldOptionInput!]){updateProjectV2Field(input:{fieldId:$f,singleSelectOptions:$o}){clientMutationId}}'
    foreach ($name in $wanted.Keys) {
        $field = $fields | Where-Object { $_.name -eq $name }
        if ($field) {
            if (-not $wanted[$name]) { continue }
            $missing = @($wanted[$name] -split ',' | Where-Object { $field.options.name -notcontains $_ })
            if (-not $missing) { continue }
            # Sending each existing option with its id keeps the values already assigned to items.
            $options = @((Invoke-GhBody @{ query = $optionQuery; variables = @{ id = $field.id } } 'graphql').data.node.options)
            $options += @($missing | ForEach-Object { @{ name = $_; color = 'GRAY'; description = '' } })
            $null = Invoke-GhBody @{ query = $updateQuery; variables = @{ f = $field.id; o = $options } } 'graphql'
            continue
        }
        if ($wanted[$name]) {
            $null = Invoke-Gh project field-create $num --owner $Org --name $name --data-type SINGLE_SELECT --single-select-options $wanted[$name]
        } else {
            $null = Invoke-Gh project field-create $num --owner $Org --name $name --data-type TEXT
        }
    }

    $statuses = 'Backlog', 'Ready', 'Research', 'In Progress', 'Validation', 'PR Review', 'Blocked', 'Done'
    $status = (Get-Fields) | Where-Object { $_.name -eq 'Status' }
    $missing = $statuses | Where-Object { $status.options.name -notcontains $_ }
    if ($missing) {
        # Replacing options clears values already assigned, so only do it on an empty project.
        if ($items.Count) { throw "Add these Status options in the UI, then re-run: $($missing -join ', ')" }
        $options = @($statuses | ForEach-Object { @{ name = $_; color = 'GRAY'; description = '' } })
        $query = 'mutation($f:ID!,$o:[ProjectV2SingleSelectFieldOptionInput!]){updateProjectV2Field(input:{fieldId:$f,singleSelectOptions:$o}){clientMutationId}}'
        $null = Invoke-GhBody @{ query = $query; variables = @{ f = $status.id; o = $options } } 'graphql'
    }
    $fields = Get-Fields

    $restFields = Invoke-Gh api "orgs/$Org/projectsV2/$num/fields?per_page=100" | ConvertFrom-Json
    $id = @{}
    foreach ($f in $restFields) { $id[$f.name] = $f.id }
    $columns = @('Title', 'Status', 'Roadmap Phase', 'Priority', 'Category', 'Dependencies', 'Execution Eligibility' |
        ForEach-Object { $id[$_] })
    $views = @(
        @{ name = 'Development Board'; layout = 'board'; vertical_group_by = @($id['Status']) }
        @{ name = 'Master Roadmap'; layout = 'table'; filter = 'has:roadmap-phase'; visible_fields = $columns; sort_by = @(, @($id['Roadmap Phase'], 'asc')) }
        @{ name = 'Performance Engineering'; layout = 'table'; filter = 'category:Performance'; visible_fields = $columns }
        @{ name = 'Active Tasks'; layout = 'table'; filter = 'execution-eligibility:Active -status:Done'; visible_fields = $columns }
        @{ name = 'Future Enhancements'; layout = 'table'; filter = 'execution-eligibility:Deferred'; visible_fields = $columns }
        @{ name = 'Completed Work'; layout = 'table'; filter = 'status:Done'; visible_fields = $columns }
    )
    $query = 'query($o:String!,$n:Int!){organization(login:$o){projectV2(number:$n){views(first:50){nodes{name}}}}}'
    $existing = (Invoke-GhBody @{ query = $query; variables = @{ o = $Org; n = $num } } 'graphql').data.organization.projectV2.views.nodes.name
    foreach ($view in $views) {
        if ($existing -notcontains $view.name) { $null = Invoke-GhBody $view "orgs/$Org/projectsV2/$num/views" }
    }

    if ($created) {
        # The empty table GitHub adds to every new project.
        $query = 'query($o:String!,$n:Int!){organization(login:$o){projectV2(number:$n){views(first:50){nodes{id name}}}}}'
        $default = (Invoke-GhBody @{ query = $query; variables = @{ o = $Org; n = $num } } 'graphql').data.organization.projectV2.views.nodes |
            Where-Object { $_.name -eq 'View 1' }
        if ($default) {
            $query = 'mutation($v:ID!){deleteProjectV2View(input:{viewId:$v}){clientMutationId}}'
            $null = Invoke-GhBody @{ query = $query; variables = @{ v = $default.id } } 'graphql'
        }
    }

    $seed = Get-Content "$PSScriptRoot\roadmap.json" -Raw | ConvertFrom-Json
    foreach ($spec in $seed.items) {
        $item = $items | Where-Object { $_.content.title -eq $spec.title } | Select-Object -First 1
        if ($item -and $item.'execution Eligibility') { continue }
        if (-not $item) {
            $item = Invoke-Gh project item-create $num --owner $Org --title $spec.title --body ($spec.body -join "`n") --format json | ConvertFrom-Json
        }
        Set-RoadmapFields $item.id $spec
    }
    foreach ($spec in $seed.content) {
        $url = "https://github.com/$Repo/$($spec.kind)/$($spec.number)"
        $item = $items | Where-Object { $_.content.url -eq $url } | Select-Object -First 1
        if ($item -and $item.'execution Eligibility') { continue }
        if (-not $item) { $item = Invoke-Gh project item-add $num --owner $Org --url $url --format json | ConvertFrom-Json }
        Set-RoadmapFields $item.id $spec
    }
    $items = @(Get-Items)
}

$issues = @(Invoke-Gh issue list --repo $Repo --state all --limit 500 --json 'number,url,state,stateReason' | ConvertFrom-Json | ForEach-Object { $_ })
$prs = @(Invoke-Gh pr list --repo $Repo --state all --limit 500 --json 'url,state,closingIssuesReferences' | ConvertFrom-Json | ForEach-Object { $_ })

# GitHub auto-adds sub-issues without any fields, so an item lacking them is filled too.
foreach ($issue in $issues | Where-Object { $_.state -eq 'OPEN' }) {
    $item = $items | Where-Object { $_.content.url -eq $issue.url } | Select-Object -First 1
    if ($item -and $item.'execution Eligibility') { continue }
    if (-not $item) { $item = Invoke-Gh project item-add $num --owner $Org --url $issue.url --format json | ConvertFrom-Json }
    $status = $null
    if (-not $item.status) { $status = 'Backlog' }
    Set-RoadmapFields $item.id ([pscustomobject]@{ status = $status; eligibility = 'Requires Verification' })
    Write-Output "added #$($issue.number)"
}

$inReview = @($prs | Where-Object { $_.state -eq 'OPEN' } | ForEach-Object { $_.url; $_.closingIssuesReferences.url })
foreach ($item in @(Get-Items)) {
    $url = $item.content.url
    if (-not $url) { continue }  # draft items are maintained by hand
    $issue = $issues | Where-Object { $_.url -eq $url } | Select-Object -First 1
    $done = ($issue.state -eq 'CLOSED' -and $issue.stateReason -eq 'COMPLETED') -or
            ($prs | Where-Object { $_.url -eq $url -and $_.state -eq 'MERGED' })
    $target = $null
    if ($done) { $target = 'Done' }
    elseif ($issue.state -eq 'OPEN' -and $item.status -eq 'Done') { $target = 'Backlog' }  # reopened
    elseif ($inReview -contains $url -and $item.status -ne 'Blocked') { $target = 'PR Review' }
    elseif ($issue.state -eq 'OPEN' -and $item.status -eq 'PR Review') { $target = 'In Progress' }  # PR closed unmerged
    if ($target -and $item.status -ne $target) {
        Set-ItemField $item.id 'Status' $target
        Write-Output "$url -> $target"
    }
}

Write-Output "Project: $($project.url)"
