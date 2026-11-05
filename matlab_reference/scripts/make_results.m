function make_results(names)
% Run the original MATLAB BasicGDIC on examples/scenarios/<name>.json and
% save what it produced as matlab_reference/results/<name>.mat plus a
% <name>.log run log. These files are the reference that the Python port
% is compared against.
%
% NAMES is a char or a cell array of scenario names (run sequentially).
% The work runs on a timer so this function returns immediately.
if ischar(names), names = {names}; end
root = fileparts(fileparts(fileparts(mfilename('fullpath'))));
t = timer('StartDelay',0.5,'ExecutionMode','singleShot', ...
    'TimerFcn',@(tm,~) job(tm,root,names));
start(t);
end

function job(tm,root,names)
results = fullfile(root,'matlab_reference','results');
if ~exist(results,'dir'), mkdir(results); end
for k = 1:numel(names)
    name = names{k};
    logf = fullfile(results,[name '.log']);
    if exist(logf,'file'), delete(logf); end
    diary(logf);
    try
        t0 = tic;
        run_scenario(fullfile(root,'examples','scenarios',[name '.json']), ...
            fullfile(results,[name '.mat']));
        fprintf('[matlab] DONE %.1f s\n',toc(t0));
    catch err
        fprintf('[matlab] ERROR %s\n',getReport(err,'extended','hyperlinks','off'));
    end
    diary off;
    close all force
end
fid = fopen(fullfile(results,'_batch_done.txt'),'w');
fprintf(fid,'%s\n',names{:});
fclose(fid);
delete(tm);
end
