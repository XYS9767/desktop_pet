# Only explicit tasks create events. No command text, arguments or output are logged.
function global:petwait {
    param([Parameter(Mandatory,Position=0)][scriptblock]$Task,[string]$Name='命令')
    $dir=Join-Path $env:LOCALAPPDATA 'BailongEnhanced\task-events'
    $id=[guid]::NewGuid().ToString('N')
    $start=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $eventFile=Join-Path $dir "$id.json"
    function Write-PetEvent([string]$state,[int]$code){
        try {
            [IO.Directory]::CreateDirectory($dir) > $null
            $data=@{id=$id;name=$Name;state=$state;code=$code;start=$start;pid=$PID}
            [IO.File]::WriteAllText("$eventFile.tmp",($data|ConvertTo-Json -Compress),[Text.UTF8Encoding]::new($false))
            Move-Item -LiteralPath "$eventFile.tmp" -Destination $eventFile -Force -ErrorAction Stop
        } catch { Write-Verbose "桌宠通知不可用" }
    }
    Write-PetEvent 'running' 0
    $result='cancelled';$exitCode=130
    try {
        $global:LASTEXITCODE=0
        & $Task
        $ok=$?
        $exitCode=$global:LASTEXITCODE
        if(!$ok -and !$exitCode){$exitCode=1}
        if($exitCode -in 130,-1073741510){$result='cancelled'}
        elseif($exitCode){$result='failed'}else{$result='success'}
    } catch [System.Management.Automation.PipelineStoppedException]{throw}
    catch {$result='failed';$exitCode=1;throw}
    finally {Write-PetEvent $result $exitCode;$global:LASTEXITCODE=$exitCode}
}
