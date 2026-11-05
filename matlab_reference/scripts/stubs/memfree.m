function [free, memsize] = memfree
% Scenario-controlled free memory (scenario field "freemem", bytes), so the
% memory-overflow question in corsequence does not depend on the machine.
free = getappdata(0,'bgdic_freemem');
if ~isempty(free)
    memsize = 16e9;
    return
end
[r, w] = system('vm_stat'); %#ok<ASGLU>
w = regexp(w,'\n','split');
i = strncmp('Pages free',w,10);
fblk = str2double(regexp(w{i}, '[0-9]*', 'match'));
i = strncmp('Pages active',w,12);
ablk = str2double(regexp(w{i}, '[0-9]*', 'match'));
i = strncmp('Pages inactive',w,14);
iblk = str2double(regexp(w{i}, '[0-9]*', 'match'));
i = strncmp('Pages wired',w,11);
wblk = str2double(regexp(w{i}, '[0-9]*', 'match'));
free = (fblk+iblk)*4096;
memsize = (fblk+ablk+iblk+wblk)*4096;
end
