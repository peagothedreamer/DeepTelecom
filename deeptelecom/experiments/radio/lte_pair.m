function lte_pair(destination, seed)
% Two independently seeded reference uplinks. No pre-existing IQ is reused.
assert(~isempty(ver('lte')) && exist('lteRMCULTool','file') == 2, ...
    'MATLAB LTE Toolbox (lteRMCULTool) is required.');
assert(~isfolder(destination), 'Use a new output directory.');
mkdir(destination);
restore = rng;
guard = onCleanup(@() rng(restore));
rmc = lteRMCUL('A3-2');
% Capture the actual single-layer allocation. ltePUSCHIndices omits DM-RS.
% Store zero-based indices into the full MATLAB column-major frame grid.
sc = lteSCFDMAInfo(rmc);
cp = double(sc.CyclicPrefixLengths(:));
assert(rmc.NTxAnts == 1 && rmc.PUSCH.NLayers == 1 && rmc.Windowing == 0);
assert(isequal(cp,repmat([10;9;9;9;9;9;9],2,1)) && rmc.TotSubframes == 10);
width = 12 * double(rmc.NULRB);
sfSymbols = numel(cp);
indices = cell(rmc.TotSubframes,1);
for sf = 0:rmc.TotSubframes-1
    ue = rmc;
    ue.NSubframe = sf;
    re = ltePUSCHIndices(ue,ue.PUSCH,{'0based','ind'});
    indices{sf+1} = double(re(:)) + sf * width * sfSymbols;
end
re0 = vertcat(indices{:});
studioLTEVersion = 1;
lteToolbox = ver('lte');
matlabVersion = version;
lteVersion = lteToolbox(1).Version;
for k = 1:2
    rng(seed + k, 'twister');
    data = randi([0 1], 40000, 1);
    [y, grid, info] = lteRMCULTool(rmc, data);
    Fs = info.SamplingRate;
    assert(isvector(y) && ~isreal(y) && all(isfinite(y(:))) && norm(y) > 0);
    assert(numel(y) == round(Fs * 0.01));
    assert(isequal(size(grid),[width,sfSymbols * rmc.TotSubframes]));
    assert(Fs == sc.SamplingRate && info.Nfft == 128);
    % Independent transmitter reference, before time-domain modulation.
    % Never demodulate the waveform to generate its own reference.
    reference = lteULDeprecode(grid(re0+1),rmc.NULRB);
    assert(numel(reference) == numel(re0) && all(isfinite(reference(:))));
    puschPlan = struct('nfft',double(info.Nfft),'cp',cp, ...
        'gridSize',size(grid),'re0',re0,'reference',reference(:), ...
        'modulation',rmc.PUSCH.Modulation);
    save(fullfile(destination,sprintf('uplink%d.mat',k)), 'y','Fs','data','rmc', ...
        'studioLTEVersion','puschPlan','matlabVersion','lteVersion','-v7');
    fprintf('MATLAB %s / LTE A3-2 / uplink %d: %d samples, %g Hz, %d RE\n', ...
        version, k, numel(y), Fs, numel(grid));
end
end
