function run_bg(names)
% Run examples/scenarios/<name>.json on a timer (so the caller returns
% immediately) and write golden/<name>.mat plus golden/<name>.log.
% NAMES is a char or a cell array of scenario names (run sequentially).
if ischar(names), names = {names}; end
root = fileparts(fileparts(mfilename('fullpath')));
t = timer('StartDelay',0.5,'ExecutionMode','singleShot', ...
    'TimerFcn',@(tm,~) job(tm,root,names));
start(t);
end

function job(tm,root,names)
for k = 1:numel(names)
    name = names{k};
    logf = fullfile(root,'golden',[name '.log']);
    if exist(logf,'file'), delete(logf); end
    diary(logf);
    try
        t0 = tic;
        run_scenario(fullfile(root,'examples','scenarios',[name '.json']), ...
            fullfile(root,'golden',[name '.mat']));
        fprintf('[oracle] DONE %.1f s\n',toc(t0));
    catch err
        fprintf('[oracle] ERROR %s\n',getReport(err,'extended','hyperlinks','off'));
    end
    diary off;
    close all force
end
fid = fopen(fullfile(root,'golden','_batch_done.txt'),'w');
fprintf(fid,'%s\n',names{:});
fclose(fid);
delete(tm);
end
