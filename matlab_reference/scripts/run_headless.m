function run_headless(name)
% Prepare a session from examples/headless/<name>.json (saved with
% infosave), run basicgdic(inputfile, outputfile) on it, and store the
% output state plus the headless console text in
% matlab_reference/results/headless_<name>.mat.
here = fileparts(mfilename('fullpath'));
root = fileparts(fileparts(here));
txt = fileread(fullfile(root,'examples','headless',[name '.json']));
txt = strrep(txt,'"@',['"' root '/']);
outdir = fullfile(root,'build','headless');
if ~exist(outdir,'dir'), mkdir(outdir); end
tmp = [tempname '.json'];
fid = fopen(tmp,'w'); fwrite(fid,txt); fclose(fid);
sc = jsondecode(txt);
run_scenario(tmp, fullfile(outdir,[name '_prep_matlab.mat']));
infile = sc.input;
outfile = fullfile(outdir,[name '_output_matlab.mat']);
if exist(outfile,'file'), delete(outfile); end

src = original_dir();
addpath(src);
stubs = fullfile(here,'stubs');
addpath(stubs);
bgdic_queue('reset');
work = tempname; mkdir(work);
copyfile(fullfile(src,'basicgdic_defaults.ini'),work);
old = cd(work);
cleanup = onCleanup(@() cleanupfn(old, stubs));
before = findall(0,'type','figure');
crash = '';
console = evalc('crash = headless_block(infile, outfile, before);');
M = load(outfile);
D = M.bgdic;
oracle.console = console;
oracle.crash = crash;
oracle.messages = bgdic_queue('messages');
oracle.inputfile = infile;
oracle.outputfile = outfile;
save(fullfile(root,'matlab_reference','results',['headless_' name '.mat']),'D','oracle','-v7');
fprintf('[matlab] headless %s done\n',name);
end

function cleanupfn(old, stubs)
cd(old);
rmpath(stubs);
close all force
end

function crash = headless_block(infile, outfile, before)
try
    basicgdic(infile, outfile);
    crash = '';
catch err
    % R2014b+ figure handles are objects: sprintf('%d',H) on line 2611
    % fails. Finish the headless block of basicgdic.m through the same
    % callbacks, printing the handle as the numeric figure number.
    crash = err.message;
    H = setdiff(findall(0,'type','figure'),before);
    H = H(1);
    S = guihandles(H);
    D = guidata(H);
    headlessstatus(sprintf('inputfile %s loaded (GUI handle is %d)',D.inputfile,H.Number));
    set(S.corliveview,'Value',1);
    headlessstatus('starting correlation');
    cb = get(S.corgo,'Callback'); feval(cb{1}, S.corgo, [], cb{2:end});
    D = guidata(H);
    D = rmfield(D,'outputfile');
    guidata(H,D);
    headlessstatus(sprintf('writing outputfile %s',outfile));
    cb = get(S.infosave,'Callback'); feval(cb{1}, S.infosave, [], cb{2:end}, outfile);
    headlessstatus(sprintf('outputfile %s saved',outfile));
    delete(H);
    headlessstatus('exiting basicgdic');
end
end
